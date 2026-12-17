"""Acceptances of the import report (Phase 10a; D10a-3).

Only a new table: a backup is made before the upgrade, with the new code on the old tables.
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "import_acceptances",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "accepted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column("seq", sa.BigInteger, sa.Identity(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("workbook_net", sa.String(40), nullable=False),
        sa.Column("app_net", sa.String(40), nullable=False),
        sa.Column("counts", sa.JSON, nullable=False),
        sa.Column("open_differences", sa.Integer, nullable=False),
        sa.Column("note", sa.String(500), nullable=False, server_default=""),
    )
    op.create_index("ix_import_acceptances_owner_id", "import_acceptances", ["owner_id"])


def downgrade():
    op.drop_table("import_acceptances")
