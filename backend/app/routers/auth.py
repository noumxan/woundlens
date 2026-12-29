from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import demo
from ..config import settings
from ..db import get_db
from ..limits import clear, hit, visitor
from ..models import RevokedToken, User, Workspace
from ..security import audit, current_user, make_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
MAX_FAILURES, WINDOW = 8, 15 * 60


def _session(user: User) -> dict:
    return {"access_token": make_token(user), "token_type": "bearer", "user": me(user)}


@router.post("/login")
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email = form.username.replace("\x00", "").strip().lower()[:120]
    who, wait = visitor(request), "Too many tries. Wait 15 minutes, then try again."
    hit(db, f"login:{who}", 60, WINDOW, message=wait)
    # counted per address as well as per account, so a stranger cannot lock a nurse out by guessing badly
    mine = f"login:{who}:{email}"
    hit(db, mine, MAX_FAILURES, WINDOW, message=wait)
    hit(db, f"login-all:{email}", 100, WINDOW, message=wait)
    user = db.scalar(select(User).where(User.email == email))
    if not verify_password(user.password_hash if user else None, form.password):
        audit(db, None, "login_failed", "auth", who=email)
        db.commit()
        raise HTTPException(401, "Email or password is wrong.")
    clear(db, mine)
    clear(db, f"login-all:{email}")
    audit(db, user, "login", "auth")
    db.commit()
    return _session(user)


@router.post("/logout", status_code=204)
def logout(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Ends this session on the server too, so a copied token stops working."""
    c = request.state.claims
    if c.get("jti"):
        db.merge(RevokedToken(jti=c["jti"], expires=datetime.fromtimestamp(c["exp"], UTC)))
        audit(db, user, "logout", "auth")
        db.commit()


@router.post("/demo", status_code=201)
def start_demo(
    request: Request, role: Literal["nurse", "specialist", "admin"] = "nurse", db: Session = Depends(get_db)
):
    """Opens a private workspace of fictional patients that deletes itself after a day."""
    if not settings.demo_enabled:
        raise HTTPException(404, "Demo workspaces are switched off.")
    busy = "You have opened a lot of demos. Try again in an hour."
    hit(db, f"demo:{visitor(request)}", settings.demo_per_visitor, 3600, message=busy)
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
