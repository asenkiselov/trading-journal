"""The agent activity log (Phase 10dc; API-P1-003, D10dc-3).

Only a new table: a backup is made before the upgrade, with the new code on the old tables.
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "agent_actions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("key_id", sa.Uuid, sa.ForeignKey("agent_keys.id", ondelete="SET NULL")),
        sa.Column("key_name", sa.String(32), nullable=False),
        sa.Column("method", sa.String(16), nullable=False),
        sa.Column("route", sa.String(200), nullable=False),
        sa.Column("status", sa.Integer, nullable=False),
        sa.Column("record_id", sa.String(64)),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column("seq", sa.BigInteger, sa.Identity(), nullable=False),
    )
    op.create_index("ix_agent_actions_owner_id", "agent_actions", ["owner_id"])
    op.create_index("ix_agent_actions_owner_at", "agent_actions", ["owner_id", "at"])


def downgrade():
    op.drop_table("agent_actions")
