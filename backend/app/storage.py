"""Where photos live. Files are named by their SHA-256, so a changed photo can never keep its old name."""

from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy.orm import Session

from .config import settings
from .models import Blob

BUNDLED = Path(__file__).parent / "demo" / "photos"  # rendered demo wounds that ship with the code


def put(db: Session, data: bytes) -> str:
    key = hashlib.sha256(data).hexdigest()
    if (BUNDLED / f"{key}.jpg").exists():
        return key
    if settings.storage_backend == "database":
        if db.get(Blob, key) is None:
            db.add(Blob(key=key, data=data))
    else:
        settings.storage.mkdir(parents=True, exist_ok=True)
        (settings.storage / f"{key}.jpg").write_bytes(data)
    return key


def get(db: Session, key: str) -> bytes | None:
    for folder in (BUNDLED, settings.storage):
        path = folder / f"{key}.jpg"
        if path.exists():
            return path.read_bytes()
    blob = db.get(Blob, key)
    return blob.data if blob else None


def remove(db: Session, key: str) -> None:
    """Call only once no image row uses the key."""
    (settings.storage / f"{key}.jpg").unlink(missing_ok=True)
    blob = db.get(Blob, key)
    if blob:
        db.delete(blob)
