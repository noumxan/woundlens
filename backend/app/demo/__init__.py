"""Private demo workspaces, built from a ready-made snapshot so opening one takes milliseconds.

`tools/build_demo_data.py` makes the snapshot by running the real pipeline over
rendered wounds. Dates are stored as days ago, so the demo never looks old.
"""

from __future__ import annotations

import json
import secrets
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import storage
from ..config import settings
from ..models import (
    Assessment,
    AuditLog,
    Episode,
    GlassSession,
    Image,
    Measurement,
    Patient,
    QualityReport,
    RateHit,
    RevokedToken,
    User,
    Workspace,
)

STAFF = {"nurse": "Maya Patel", "specialist": "Daniel Okafor", "admin": "Demo Admin"}


@lru_cache
def snapshot() -> list[dict]:
    return json.loads((Path(__file__).parent / "snapshot.json").read_text())


def create(db: Session) -> dict[str, User]:
    expires = datetime.now(UTC) + timedelta(hours=settings.demo_hours)
    w = Workspace(name="Demo community team", demo=True, expires_at=expires)
    db.add(w)
    db.flush()
    # these accounts have no usable password: the only way in is the token handed out now
    users = {
        role: User(
            workspace_id=w.id,
            email=f"{role}-{w.id[:12]}@demo.woundlens",
            name=name,
            role=role,
            password_hash="!" + secrets.token_hex(8),
        )
        for role, name in STAFF.items()
    }
    db.add_all(users.values())
    fill(db, w, users["nurse"])
    return users


def fill(db: Session, w: Workspace, author: User) -> None:
    today = date.today()
    for p in snapshot():
        patient = Patient(workspace_id=w.id, code=p["code"], name=p["name"], birth_year=p["birth_year"])
        episode = Episode(
            patient=patient,
            site=p["site"],
            started_on=today - timedelta(days=p["started_days_ago"]),
            profile=p["profile"],
        )
        for v in p["visits"]:
            a = Assessment(
                episode=episode,
                taken_on=today - timedelta(days=v["days_ago"]),
                author=author,
                notes="",
                **{
                    k: v[k]
                    for k in (
                        "exudate",
                        "pain",
                        "signs",
                        "red_flags",
                        "vitals",
                        "bed",
                        "care",
                        "ruler_length",
                        "ruler_width",
                    )
                },
            )
            a.image = Image(**v["image"])
            a.quality = QualityReport(**v["quality"])
            if v["measurement"]:
                a.measurement = Measurement(**v["measurement"])
        db.add(patient)
    db.flush()


def purge(db: Session, limit: int = 20) -> int:
    """Deletes expired demo workspaces and any photo nobody else uses."""
    due = db.scalars(
        select(Workspace).where(Workspace.demo, Workspace.expires_at < datetime.now(UTC)).limit(limit)
    ).all()
    for w in due:
        patients = db.scalars(select(Patient).where(Patient.workspace_id == w.id)).all()
        episodes = [e.id for p in patients for e in p.episodes]
        keys = {a.image.sha256 for p in patients for e in p.episodes for a in e.assessments}
        db.execute(delete(GlassSession).where(GlassSession.episode_id.in_(episodes)))
        for p in patients:
            db.delete(p)
        db.flush()
        db.execute(delete(AuditLog).where(AuditLog.workspace_id == w.id))
        db.execute(delete(User).where(User.workspace_id == w.id))
        db.execute(delete(Workspace).where(Workspace.id == w.id))
        used = set(db.scalars(select(Image.sha256).where(Image.sha256.in_(keys))))
        for key in keys - used:
            storage.remove(db, key)
    now = datetime.now(UTC)
    db.execute(delete(RateHit).where(RateHit.ends < int(now.timestamp())))
    db.execute(delete(RevokedToken).where(RevokedToken.expires < now))
    db.execute(delete(AuditLog).where(AuditLog.workspace_id.is_(None), AuditLog.at < now - timedelta(days=30)))
    db.flush()
    return len(due)
