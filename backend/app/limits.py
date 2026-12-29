"""Counts requests in the database, so a limit holds across every server and not just the one that was hit."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import time

from fastapi import HTTPException, Request
from sqlalchemy import case, delete
from sqlalchemy.orm import Session

from .config import settings
from .models import RateHit


def visitor(request: Request) -> str:
    """The caller's address, scrambled so that no real address is stored."""
    from .security import signing_key

    # only a header that the proxy in front overwrites can be believed
    raw = request.headers.get(settings.ip_header, "") if settings.ip_header else ""
    raw = raw.split(",")[0].strip() or (request.client.host if request.client else "")
    try:
        ip = ipaddress.ip_address(raw)
        if ip.version == 6:  # one home or phone owns a whole /64
            raw = str(ipaddress.ip_network((ip, 64), strict=False))
    except ValueError:
        raw = "unknown"
    return hmac.new(signing_key().encode(), f"ip:{raw}".encode(), hashlib.sha256).hexdigest()[:24]


def hit(db: Session, key: str, most: int, seconds: int, amount: int = 1, message: str = "") -> None:
    """Adds to a counter and refuses once it passes `most`. Counting first means parallel requests cannot slip by."""
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    key = hashlib.sha256(key.encode()).hexdigest()
    now = int(time.time())
    start = now // seconds * seconds
    new = insert(RateHit).values(key=key, start=start, count=amount, ends=start + seconds)
    total = db.scalar(
        new.on_conflict_do_update(
            index_elements=[RateHit.key],
            set_={
                "count": case((RateHit.start == start, RateHit.count + amount), else_=amount),
                "start": start,
                "ends": start + seconds,
            },
        ).returning(RateHit.count)
    )
    db.commit()
    if total > most:
        wait = start + seconds - now
        text = message or "Too many requests. Wait a moment, then try again."
        raise HTTPException(429, text, headers={"Retry-After": str(wait)})


def clear(db: Session, key: str) -> None:
    db.execute(delete(RateHit).where(RateHit.key == hashlib.sha256(key.encode()).hexdigest()))
