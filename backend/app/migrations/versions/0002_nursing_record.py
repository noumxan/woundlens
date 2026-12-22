"""nursing record"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("assessments", schema=None) as batch_op:
        batch_op.add_column(sa.Column("bed", sa.JSON(), server_default="{}", nullable=False))
        batch_op.add_column(sa.Column("care", sa.JSON(), server_default="{}", nullable=False))

    with op.batch_alter_table("episodes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("profile", sa.JSON(), server_default="{}", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("episodes", schema=None) as batch_op:
        batch_op.drop_column("profile")

    with op.batch_alter_table("assessments", schema=None) as batch_op:
        batch_op.drop_column("care")
        batch_op.drop_column("bed")
