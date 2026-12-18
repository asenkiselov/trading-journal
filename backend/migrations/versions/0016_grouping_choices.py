"""The trader's merges and splits of entries (Phase 10da; TRD-P1-001, D10da-1).

Only a new table: a backup is made before the upgrade, with the new code on the old tables.
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "grouping_choices",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "fill_id", sa.Uuid, sa.ForeignKey("fills.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("group_key", sa.String(80), nullable=False),
        sa.Column("author", sa.String(64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("fill_id", name="uq_grouping_choices_fill"),
    )
    op.create_index("ix_grouping_choices_owner_id", "grouping_choices", ["owner_id"])


def downgrade():
    op.drop_table("grouping_choices")
