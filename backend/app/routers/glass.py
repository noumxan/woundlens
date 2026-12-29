"""Smart-glasses companion.

The phone creates a six-character code. The glasses claim it once and get their
own key, which only opens this one visit and expires after 30 minutes.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile
from sqlalchemy import update
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..evidence import quality
from ..limits import hit, visitor
from ..models import Assessment, Episode, GlassSession, User
from ..schemas import Id
from ..security import audit, current_user, require
from ..service import assessment_out
from .records import decode_image, model_run, owned, replace_failed, store_assessment

router = APIRouter(prefix="/api/glass", tags=["glass"])
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
COMMANDS = {"capture", "next", "help"}


def _live(db: Session, code: str) -> GlassSession:
    code = code.upper()
    g = db.get(GlassSession, code) if len(code) == 6 and set(code) <= set(ALPHABET) else None
    exp = g and (g.expires if g.expires.tzinfo else g.expires.replace(tzinfo=UTC))
    if g is None or exp < datetime.now(UTC):
        raise HTTPException(404, "This code has expired. Make a new one on the phone.")
    return g


def paired(code: str, x_glass_key: str = Header(), db: Session = Depends(get_db)) -> GlassSession:
    g = _live(db, code)
    if g.key_hash is None or not hmac.compare_digest(g.key_hash, hashlib.sha256(x_glass_key.encode()).hexdigest()):
        raise HTTPException(401, "These glasses are not paired.")
    return g


@router.post("/sessions", status_code=201)
def start(episode_id: Id, db: Session = Depends(get_db), user: User = Depends(require("nurse", "specialist"))):
    owned(db, Episode, episode_id, user)
    code = "".join(secrets.choice(ALPHABET) for _ in range(6))
    db.add(
        GlassSession(
            code=code, episode_id=episode_id, user_id=user.id, expires=datetime.now(UTC) + timedelta(minutes=30)
        )
    )
    audit(db, user, "glasses_code_created", f"episode:{episode_id}")
    db.commit()
    return {"code": code, "minutes": 30}


@router.post("/{code}/claim")
def claim(request: Request, code: str, db: Session = Depends(get_db)):
    hit(db, f"claim:{visitor(request)}", 20, 600)  # codes are short, so guessing must be slow
    g = _live(db, code)
    key = secrets.token_urlsafe(24)
    # one statement, so two people claiming at once cannot both win
    won = db.execute(
        update(GlassSession)
        .where(GlassSession.code == g.code, GlassSession.key_hash.is_(None))
        .values(key_hash=hashlib.sha256(key.encode()).hexdigest())
    )
    if won.rowcount != 1:
        raise HTTPException(409, "This code is already in use.")
    audit(db, db.get(User, g.user_id), "glasses_paired", f"episode:{g.episode_id}")
    db.commit()
    return {"key": key}


@router.get("/{code}/view")
def view(g: GlassSession = Depends(paired), db: Session = Depends(get_db)):
    """The little the wearer needs. The patient's name is left out in case someone else sees the lens."""
    e = db.get(Episode, g.episode_id)
    rows = e.assessments
    last = next((a for a in reversed(rows) if a.measurement), None)
    now = db.get(Assessment, g.assessment_id) if g.assessment_id else None
    out = assessment_out(now) if now else None
    return {
        "code": e.patient.code,
        "site": e.site,
        "last": last and {"date": last.taken_on, "area_cm2": round(last.measurement.area_cm2, 1)},
        "current": out
        and {
            "grade": out["quality"]["grade"],
            "problems": [c["message"] for c in out["quality"]["checks"] if c["level"] != "pass"],
            "area_cm2": out["measurement"] and out["measurement"]["area_cm2"],
            "action": out["safety"]["action"],
            "text": out["safety"]["text"],
            "discrepancies": [d["title"] for d in out["discrepancies"]],
        },
    }


@router.post("/{code}/command")
def command(name: str, g: GlassSession = Depends(paired), db: Session = Depends(get_db)):
    if name not in COMMANDS:
        raise HTTPException(422, "Unknown command.")
    g.command, g.command_at = name, datetime.now(UTC)
    db.commit()
    return {"ok": True}


@router.post("/{code}/photo", status_code=201, dependencies=[Depends(model_run)])
def photo(photo: UploadFile = File(), g: GlassSession = Depends(paired), db: Session = Depends(get_db)):
    """A frame from the glasses camera. A grade C frame is refused so it can be retaken on the spot."""
    img = decode_image(photo.file.read(settings.max_upload_mb * 1024 * 1024 + 1))
    report, _ = quality.assess(img)
    if report["grade"] == "C":
        return {
            "stored": False,
            "grade": "C",
            "problems": [c["message"] for c in report["checks"] if c["level"] == "fail"],
        }
    e, user = db.get(Episode, g.episode_id), db.get(User, g.user_id)
    replace_failed(db, e, user, date.today())
    if any(a.taken_on == date.today() for a in e.assessments):
        raise HTTPException(409, "Today's assessment already has a photo.")
    prev = e.assessments[-1] if e.assessments else None
    a = store_assessment(
        db,
        e,
        user,
        img,
        date.today(),
        prev.exudate if prev else "none",
        None,
        "Photo from glasses. Exudate carried over, please confirm.",
    )
    db.flush()
    g.assessment_id = a.id
    audit(db, user, "assessment_created", f"assessment:{a.id}", grade=report["grade"], device="glasses")
    db.commit()
    return {"stored": True, "grade": report["grade"], "problems": []}


@router.get("/{code}/phone")
def phone(code: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """What the phone polls while glasses are paired."""
    g = _live(db, code)
    if g.user_id != user.id:
        raise HTTPException(403, "This session belongs to someone else.")
    return {
        "paired": g.key_hash is not None,
        "command": g.command,
        "command_at": g.command_at,
        "assessment_id": g.assessment_id,
    }


@router.post("/{code}/link/{aid}")
def link(code: str, aid: Id, db: Session = Depends(get_db), user: User = Depends(current_user)):
    g = _live(db, code)
    a = db.get(Assessment, aid)
    if g.user_id != user.id or a is None or a.episode_id != g.episode_id:
        raise HTTPException(403, "This visit does not match the paired glasses.")
    g.assessment_id = aid
    db.commit()
    return {"ok": True}
