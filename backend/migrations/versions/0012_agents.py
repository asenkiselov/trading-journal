"""Agent keys and agent entries.

Only new tables: a backup is made before the upgrade, with the new code on the old tables.
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = depends_on = None

CLOCK = sa.text("clock_timestamp()")


def owner():
    return sa.Column(
        "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def instant(name, nullable=True, **more):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, **more)


def seq():
    return sa.Column("seq", sa.BigInteger, sa.Identity(), nullable=False)


def upgrade():
    op.create_table(
        "agent_keys",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("prefix", sa.String(8), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        instant("created_at", False, server_default=CLOCK),
        instant("last_used_at"),
        instant("revoked_at"),
        seq(),
    )
    op.create_index("ix_agent_keys_owner_id", "agent_keys", ["owner_id"])
    op.create_index("uq_agent_keys_name", "agent_keys", ["owner_id", "name"], unique=True)
    op.create_table(
        "agent_entries",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("trade_id", sa.Uuid, sa.ForeignKey("trades.id", ondelete="SET NULL")),
        sa.Column("symbol", sa.String(40)),
        sa.Column("field", sa.String(12), nullable=False),
        sa.Column("value", sa.JSON, nullable=False),
        sa.Column("author", sa.String(64), nullable=False),
        instant("created_at", False, server_default=CLOCK),
        instant("decided_at"),
        sa.Column("decision", sa.String(9)),
        sa.Column("decided_by", sa.String(64)),
        seq(),
    )
    op.create_index("ix_agent_entries_owner_id", "agent_entries", ["owner_id"])
    op.create_index("ix_agent_entries_trade_id", "agent_entries", ["trade_id"])
    op.create_index(
        "uq_agent_entries_trade",
        "agent_entries",
        ["trade_id", "field"],
        unique=True,
        postgresql_where=sa.text("decided_at IS NULL AND trade_id IS NOT NULL"),
    )
    op.create_index(
        "uq_agent_entries_symbol",
        "agent_entries",
        ["owner_id", "symbol", "field"],
        unique=True,
        postgresql_where=sa.text("decided_at IS NULL AND symbol IS NOT NULL"),
    )


def downgrade():
    op.drop_table("agent_entries")
    op.drop_table("agent_keys")
