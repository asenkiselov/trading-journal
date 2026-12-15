"""Watchlist, plans and their versions, and from when the plan rule applies.

Only new tables: a backup is made before the upgrade, with the new code on the old tables.

Users that exist get today as their start: their earlier trades keep the setup rule.
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = depends_on = None

NUMBER = sa.Numeric(20, 8)
CLOCK = sa.text("clock_timestamp()")


def owner(**more):
    return sa.Column(
        "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **more
    )


def instant(name, nullable=True, **more):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, **more)


def seq():
    return sa.Column("seq", sa.BigInteger, sa.Identity(), nullable=False)


def upgrade():
    op.create_table(
        "watchlist_entries",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("symbol", sa.String(40), nullable=False),
        sa.Column("direction", sa.String(5), nullable=False),
        sa.Column("status", sa.String(7), nullable=False),
        sa.Column("pivot", NUMBER),
        sa.Column("alert_price", NUMBER),
        sa.Column("note", sa.Text, nullable=False, server_default=""),
        sa.Column("entry_date", sa.Date, nullable=False),
        instant("created_at", False, server_default=sa.func.now()),
        instant("updated_at", False, server_default=sa.func.now()),
        seq(),
        sa.CheckConstraint("status in ('WATCH', 'NOT YET', 'NO')", name="ck_watchlist_status"),
        sa.CheckConstraint("direction in ('long', 'short')", name="ck_watchlist_direction"),
    )
    op.create_index("ix_watchlist_entries_owner_id", "watchlist_entries", ["owner_id"])
    op.create_table(
        "watchlist_changes",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column(
            "entry_id",
            sa.Uuid,
            sa.ForeignKey("watchlist_entries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("old", sa.JSON),
        sa.Column("new", sa.JSON, nullable=False),
        sa.Column("author", sa.String(64), nullable=False),
        instant("created_at", False, server_default=CLOCK),
        seq(),
    )
    op.create_index("ix_watchlist_changes_owner_id", "watchlist_changes", ["owner_id"])
    op.create_index("ix_watchlist_changes_entry_id", "watchlist_changes", ["entry_id"])
    op.create_table(
        "plans",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("broker", sa.String(20), nullable=False),
        sa.Column("account", sa.String(32), nullable=False),
        sa.Column("symbol", sa.String(40), nullable=False),
        sa.Column("direction", sa.String(5), nullable=False),
        instant("identified_at", False, server_default=CLOCK),
        sa.Column("author", sa.String(64), nullable=False),
        instant("accepted_at"),
        instant("cancelled_at"),
        sa.Column("trade_id", sa.Uuid, sa.ForeignKey("trades.id", ondelete="SET NULL")),
        sa.Column("link_kind", sa.String(4)),
        sa.Column("pending_trade_id", sa.Uuid, sa.ForeignKey("trades.id", ondelete="SET NULL")),
        instant("linked_at"),
        sa.Column("ever_linked", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("released", sa.Boolean, nullable=False, server_default="false"),
        seq(),
        sa.CheckConstraint("direction in ('long', 'short')", name="ck_plans_direction"),
        sa.CheckConstraint("link_kind in ('auto', 'user')", name="ck_plans_link_kind"),
    )
    op.create_index("ix_plans_owner_id", "plans", ["owner_id"])
    op.create_index(
        "uq_plans_trade",
        "plans",
        ["trade_id"],
        unique=True,
        postgresql_where=sa.text("trade_id IS NOT NULL"),
    )
    op.create_table(
        "plan_versions",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column(
            "plan_id", sa.Uuid, sa.ForeignKey("plans.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("setup_id", sa.Uuid, sa.ForeignKey("setups.id")),
        sa.Column("setup_text", sa.String(120)),
        sa.Column("entry", NUMBER, nullable=False),
        sa.Column("stop", NUMBER, nullable=False),
        sa.Column("verdict", sa.String(16), nullable=False),
        sa.Column("conditions", sa.Text, nullable=False, server_default=""),
        sa.Column("analysis_note", sa.Text, nullable=False, server_default=""),
        sa.Column("account_value", NUMBER),
        sa.Column("risk_limit", NUMBER),
        sa.Column("position_limit", NUMBER),
        sa.Column("shares", sa.BigInteger),
        sa.Column("risk", NUMBER),
        sa.Column("target_2r", NUMBER),
        sa.Column("target_3r", NUMBER),
        sa.Column("size_reason", sa.String(80)),
        sa.Column("author", sa.String(64), nullable=False),
        instant("created_at", False, server_default=CLOCK),
        seq(),
        sa.CheckConstraint(
            "verdict in ('FAIL', 'CONDITIONAL_PASS')", name="ck_plan_versions_verdict"
        ),
    )
    op.create_index("ix_plan_versions_owner_id", "plan_versions", ["owner_id"])
    op.create_index("ix_plan_versions_plan_id", "plan_versions", ["plan_id"])
    op.create_table(
        "plan_starts",
        sa.Column(
            "owner_id",
            sa.Uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        instant("since", False),
    )
    op.create_table(
        "plan_refusals",
        sa.Column(
            "trade_id",
            sa.Uuid,
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        owner(),
    )
    op.create_index("ix_plan_refusals_owner_id", "plan_refusals", ["owner_id"])
    op.execute("insert into plan_starts (owner_id, since) select id, now() from users")


def downgrade():
    op.drop_table("plan_starts")
    op.drop_table("plan_versions")
    op.drop_table("plans")
    op.drop_table("watchlist_changes")
    op.drop_table("watchlist_entries")
    op.drop_table("plan_refusals")
