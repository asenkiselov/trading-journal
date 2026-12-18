"""How a sync run got its report: the IBKR service or a downloaded file (Phase 10db; SYNC-P1-001).

Only a new column with a default: a backup is made before the upgrade, with the new code on the
old tables.
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = depends_on = None


def upgrade():
    op.add_column(
        "sync_runs",
        sa.Column("source", sa.String(8), server_default="service", nullable=False),
    )


def downgrade():
    op.drop_column("sync_runs", "source")
