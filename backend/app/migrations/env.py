from alembic import context

from app import models  # noqa: F401  registers every table
from app.db import Base, engine


def run(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


given = context.config.attributes.get("connection")
if given is not None:
    run(given)
else:
    with engine.begin() as c:
        run(c)
