"""Model lab, audit log and the O5 task study."""

from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import study
from ..config import settings
from ..db import get_db
from ..evidence import coach, quality, segment
from ..models import AuditLog, StudyResponse, User
from ..schemas import StudyIn
from ..security import audit, current_user, require, verify_audit
from .records import decode_image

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


@router.post("/lab/analyse")
def analyse(photo: UploadFile = File(), user: User = Depends(current_user)):
    """Runs the pipeline on a photo without storing it."""
    img = decode_image(photo.file.read(settings.max_upload_mb * 1024 * 1024 + 1))
    report, m = quality.assess(img)
    return {
        "width": img.shape[1],
        "height": img.shape[0],
        "quality": {k: report[k] for k in ("grade", "checks", "marker")},
        "suggestion": segment.suggest(img, m.corners if m else None, report["grade"] != "C"),
    }


@router.post("/lab/coach")
def coach_frame(photo: UploadFile = File(), scale: float = 1.0, _: User = Depends(current_user)):
    """Live advice for one small preview frame. Nothing is stored."""
    img = decode_image(photo.file.read(2 * 1024 * 1024 + 1))
    return coach.advise(img, min(8.0, max(0.25, scale)))


@router.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    return verify_audit(db, user.workspace_id)


@router.get("/audit")
def audit_log(limit: int = 100, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.workspace_id == user.workspace_id)
        .order_by(AuditLog.id.desc())
        .limit(min(limit, 500))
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


@router.get("/study-export.csv", response_class=PlainTextResponse)
def study_export(db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    if user.workspace.demo:
        raise HTTPException(403, "Study answers are not available in a demo workspace.")
    buf = io.StringIO()
    w = csv.writer(buf)
    cols = ["participant", "task", "condition", "answer", "correct", "confidence", "millis", "at"]
    w.writerow(cols)
    for r in db.scalars(select(StudyResponse).order_by(StudyResponse.id)):
        w.writerow([getattr(r, c) for c in cols])
    audit(db, user, "study_exported", "study")
    db.commit()
    return buf.getvalue()
