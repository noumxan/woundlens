"""Model lab, audit log and the O5 task study."""

from __future__ import annotations

import csv
import io
import json

import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import study
from ..config import settings
from ..db import get_db
from ..evidence import coach, quality, segment
from ..evidence.measure import area_cm2, polygon_area, validate
from ..models import AuditLog, StudyResponse, User
from ..schemas import AreaIn, StudyIn
from ..security import audit, current_user, require, verify_audit
from .records import decode_image, model_run

router = APIRouter(prefix="/api", tags=["lab"])


def study_open() -> None:
    if not settings.study_enabled:
        raise HTTPException(404, "The study is not running on this site.")


@router.get("/models")
def model_metrics():
    """Measured results as written by the ml/ scripts. Nothing here is typed in by hand."""
    out = {}
    for name in ("seg", "boundary", "tap", "tissue", "quality", "phantom", "certainty", "expert"):
        p = settings.metrics_dir / f"{name}_metrics.json"
        out[name] = json.loads(p.read_text()) if p.exists() else None
    return out


@router.post("/lab/analyse", dependencies=[Depends(model_run)])
def analyse(
    photo: UploadFile = File(), x: float | None = None, y: float | None = None, user: User = Depends(current_user)
):
    """Runs the pipeline on a photo without storing it. With a tap (x, y), outlines and measures what is under it."""
    img = decode_image(photo.file.read(settings.max_upload_mb * 1024 * 1024 + 1))
    report, m = quality.assess(img)
    corners, usable = m.corners if m else None, report["grade"] != "C"
    if x is None or y is None:
        found = segment.suggest(img, corners, usable)
    elif 0 <= x <= img.shape[1] and 0 <= y <= img.shape[0]:
        found = segment.outline_at(img, x, y, corners, usable)
    else:
        raise HTTPException(422, "That point is outside the photo.")
    area = None
    if found and found["polygon"] and m:
        cm2 = area_cm2(np.asarray(found["polygon"], float), corners, img.shape[:2])
        area = {"area_cm2": round(cm2, 2), **segment.area_range(cm2, "model")}
    return {
        "width": img.shape[1],
        "height": img.shape[0],
        "quality": {k: report[k] for k in ("grade", "checks", "marker")},
        "suggestion": found,
        "area": area,
    }


@router.post("/lab/area")
def lab_area(body: AreaIn, _: User = Depends(current_user)):
    """Measures an outline that was corrected by hand. Nothing is stored."""
    try:
        p = validate(body.polygon, (body.height, body.width))
    except ValueError as err:
        raise HTTPException(422, str(err)) from None
    corners = np.asarray(body.corners, float)
    if not np.isfinite(corners).all() or polygon_area(corners) < 25:
        raise HTTPException(422, "The marker is not usable.")
    return {"area_cm2": round(area_cm2(p, corners, (body.height, body.width)), 2)}


@router.post("/lab/coach")
def coach_frame(photo: UploadFile = File(), scale: float = 1.0, _: User = Depends(current_user)):
    """Live advice for one small preview frame. Nothing is stored."""
    img = decode_image(photo.file.read(2 * 1024 * 1024 + 1))
    return coach.advise(img, min(8.0, max(0.25, scale)))


@router.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    return verify_audit(db, user.workspace_id)


@router.get("/audit")
def audit_log(
    limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), user: User = Depends(require("admin"))
):
    rows = db.scalars(
        select(AuditLog).where(AuditLog.workspace_id == user.workspace_id).order_by(AuditLog.id.desc()).limit(limit)
    )
    return [{"at": r.at, "user": r.user, "action": r.action, "target": r.target, "detail": r.detail} for r in rows]


@router.get("/study/{participant}")
def study_plan(participant: str, db: Session = Depends(get_db), _: None = Depends(study_open)):
    if not study.valid(participant):
        raise HTTPException(422, "Participant codes look like P01.")
    done = set(db.scalars(select(StudyResponse.task).where(StudyResponse.participant == participant)))
    return {
        "participant": participant,
        "tasks": [{**t, "done": t["id"] in done} for t in study.plan(participant)],
        "sus_done": "sus" in done,
    }


@router.post("/study", status_code=201)
def study_answer(body: StudyIn, db: Session = Depends(get_db), _: None = Depends(study_open)):
    try:
        correct = study.mark(body.participant, body.task, body.condition, body.answer)
    except ValueError as err:
        raise HTTPException(422, str(err)) from None
    db.add(StudyResponse(**body.model_dump(), correct=correct))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This task was already answered.") from None
    return {"saved": True}


def _plain(v):
    """Stops a spreadsheet from running an answer as a formula."""
    return f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v


@router.get("/study-export.csv", response_class=PlainTextResponse)
def study_export(db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    if user.workspace.demo:
        raise HTTPException(403, "Study answers are not available in a demo workspace.")
    buf = io.StringIO()
    w = csv.writer(buf)
    cols = ["participant", "task", "condition", "answer", "correct", "confidence", "millis", "at"]
    w.writerow(cols)
    for r in db.scalars(select(StudyResponse).order_by(StudyResponse.id)):
        w.writerow([_plain(getattr(r, c)) for c in cols])
    audit(db, user, "study_exported", "study")
    db.commit()
    return buf.getvalue()
