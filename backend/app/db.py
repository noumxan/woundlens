from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from .config import SERVERLESS, settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    if not url.startswith("sqlite"):
        # hosted Postgres sits behind a pooler: let it do the pooling, and avoid prepared statements it cannot track
        extra = {"poolclass": NullPool} if SERVERLESS else {"pool_pre_ping": True}
        return create_engine(url, connect_args={"prepare_threshold": None}, **extra)
    if "///" in url and ":memory:" not in url:
        from pathlib import Path

        Path(url.split("///")[1]).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False})
    event.listen(engine, "connect", lambda c, _: c.execute("PRAGMA foreign_keys=ON"))
    return engine


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as s:
        yield s
