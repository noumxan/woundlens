from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal, get_db
from .limits import hit
from .models import AppSecret, AuditLog, RevokedToken, User


def as_utc(t: datetime) -> datetime:
    """SQLite drops the time zone, so put it back."""
    return t if t.tzinfo else t.replace(tzinfo=UTC)


hasher = PasswordHasher()
_DUMMY = hasher.hash("no-such-user")
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def verify_password(stored: str | None, given: str) -> bool:
    """Always does the hashing work, so timing does not reveal which emails exist."""
    try:
        hasher.verify(stored or _DUMMY, given)
        return stored is not None
    except (VerifyMismatchError, InvalidHashError):  # demo accounts hold no real hash
        return False


@lru_cache
def signing_key() -> str:
    """The configured secret, or one made on first use and shared through the database."""
    if settings.secret:
        return settings.secret
    with SessionLocal() as db:
        row = db.get(AppSecret, 1)
        if row is None:
            db.add(AppSecret(id=1, value=secrets.token_hex(32)))
            try:
                db.commit()
            except IntegrityError:  # another server got there first
                db.rollback()
            row = db.get(AppSecret, 1)
        return row.value


def make_token(user: User) -> str:
    exp = datetime.now(UTC) + timedelta(minutes=settings.token_minutes)
    return jwt.encode(
        {"sub": str(user.id), "ws": user.workspace_id, "exp": exp, "jti": secrets.token_hex(16)},
        signing_key(),
        algorithm="HS256",
    )


def current_user(request: Request, token: str = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    try:
        claims = jwt.decode(token, signing_key(), algorithms=["HS256"])
        uid, ws = int(claims["sub"]), claims["ws"]
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise HTTPException(401, "Sign in again.") from None
    jti = claims.get("jti")
    if jti and db.get(RevokedToken, jti):
        raise HTTPException(401, "Sign in again.")
    user = db.get(User, uid)
    # the workspace check stops an old token reaching someone else if ids are ever reused
    if user is None or user.workspace_id != ws:
        raise HTTPException(401, "Sign in again.")
    if user.workspace.expires_at and as_utc(user.workspace.expires_at) < datetime.now(UTC):
        raise HTTPException(401, "This demo workspace has expired. Start a new one.")
    hit(db, f"user:{uid}", 400, 60)
    request.state.claims = claims
    return user


def require(*roles: str) -> Callable:
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Your role cannot do this.")
        return user

    return dep


def _sig(image_id: int, exp: int) -> str:
    return hmac.new(signing_key().encode(), f"img:{image_id}:{exp}".encode(), hashlib.sha256).hexdigest()


def sign_image(image_id: int) -> str:
    # rounded so the browser can cache the photo between page loads
    step = settings.image_url_minutes * 60
    exp = (int(time.time()) // step + 2) * step
    return f"/api/images/{image_id}?exp={exp}&sig={_sig(image_id, exp)}"


def check_image_signature(image_id: int, exp: int, sig: str) -> None:
    if exp < time.time() or not hmac.compare_digest(sig.encode(), _sig(image_id, exp).encode()):
        raise HTTPException(403, "This image link has expired.")


def _link(previous: str, row: AuditLog) -> str:
    body = json.dumps([previous, row.stamp, row.user, row.action, row.target, row.detail], sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def audit(db: Session, user: User | None, action: str, target: str, who: str = "", **detail) -> None:
    """Adds an entry locked to the one before it in the same workspace, so later edits or deletions show up."""
    ws = user.workspace_id if user else None
    if db.get_bind().dialect.name == "postgresql":
        # one writer per workspace at a time keeps its chain straight
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:w))"), {"w": f"audit:{ws}"})
    db.flush()
    mine = AuditLog.workspace_id.is_(None) if ws is None else AuditLog.workspace_id == ws
    previous = db.scalar(select(AuditLog.chain).where(mine).order_by(AuditLog.id.desc()).limit(1)) or ""
    row = AuditLog(workspace_id=ws, user=user.email if user else who, action=action, target=target)
    row.detail = json.loads(json.dumps(detail))
    row.at = datetime.now(UTC)
    row.stamp = row.at.isoformat()
    row.chain = _link(previous, row)
    db.add(row)
    db.flush()


def verify_audit(db: Session, workspace_id: str) -> dict:
    """Recomputes the whole chain. Cutting entries off the end is only caught by comparing `head` with a saved copy."""
    previous, n = "", 0
    for row in db.scalars(select(AuditLog).where(AuditLog.workspace_id == workspace_id).order_by(AuditLog.id)):
        if row.chain != _link(previous, row):
            return {"intact": False, "checked": n, "broken_at": row.id, "head": None}
        previous, n = row.chain, n + 1
    return {"intact": True, "checked": n, "broken_at": None, "head": previous}
