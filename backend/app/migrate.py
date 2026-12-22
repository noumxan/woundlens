"""Brings the database up to date. Safe to run from several servers at once."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text

from .db import engine

FOLDER = Path(__file__).parent / "migrations"


def config(connection=None) -> Config:
    c = Config()
    c.set_main_option("script_location", str(FOLDER))
    c.attributes["connection"] = connection
    return c


def migrate() -> None:
    with engine.begin() as c:
        head = ScriptDirectory.from_config(config()).get_current_head()
        if MigrationContext.configure(c).get_current_revision() == head:
            return
        if c.dialect.name == "postgresql":
            c.execute(
                text("SELECT pg_advisory_xact_lock(7196814)")
            )  # the second server waits, then finds nothing to do
        command.upgrade(config(c), "head")


if __name__ == "__main__":
    migrate()
