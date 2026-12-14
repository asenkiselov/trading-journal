"""Backup: the record of each run."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = depends_on = None

INSTANT = sa.DateTime(timezone=True)


def upgrade():
    op.create_table(
        "backup_runs",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("started_at", INSTANT, nullable=False),
        sa.Column("finished_at", INSTANT, nullable=True),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("size", sa.BigInteger, nullable=True),
        sa.Column("error", sa.String(300), nullable=True),
    )


def downgrade():
    op.drop_table("backup_runs")
