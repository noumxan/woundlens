from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import demo
from ..config import settings
from ..db import get_db
from ..models import AuditLog, User, Workspace
from ..security import audit, current_user, make_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
MAX_FAILURES, WINDOW = 8, timedelta(minutes=15)


def _session(user: User) -> dict:
    return {"access_token": make_token(user), "token_type": "bearer", "user": me(user)}


@router.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email = form.username.strip().lower()[:120]
    failures = db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.user == email, AuditLog.action == "login_failed", AuditLog.at > datetime.now(UTC) - WINDOW)
    )
    if failures >= MAX_FAILURES:
        raise HTTPException(429, "Too many tries. Wait 15 minutes, then try again.")
    user = db.scalar(select(User).where(User.email == email))
    if not verify_password(user.password_hash if user else None, form.password):
        audit(db, None, "login_failed", "auth", who=email)
        db.commit()
        raise HTTPException(401, "Email or password is wrong.")
    audit(db, user, "login", "auth")
    db.commit()
    return _session(user)


@router.post("/demo", status_code=201)
def start_demo(role: Literal["nurse", "specialist", "admin"] = "nurse", db: Session = Depends(get_db)):
    """Opens a private workspace of fictional patients that deletes itself after a day."""
    if not settings.demo_enabled:
        raise HTTPException(404, "Demo workspaces are switched off.")
    hour = datetime.now(UTC) - timedelta(hours=1)
    recent = select(func.count()).select_from(Workspace).where(Workspace.demo, Workspace.created_at > hour)
    if db.scalar(recent) >= settings.demo_per_hour:
        raise HTTPException(429, "The demo is busy. Try again in a few minutes.")
    demo.purge(db)
    users = demo.create(db)
    audit(db, users[role], "demo_started", "workspace")
    db.commit()
    return _session(users[role])


@router.get("/me")
def me(user: User = Depends(current_user)):
    w = user.workspace
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "workspace": {"name": w.name, "demo": w.demo, "expires_at": w.expires_at},
    }
