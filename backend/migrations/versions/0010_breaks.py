"""Break records, how the last check went, and which stops came from a merged entry.

Only new tables: a backup is made before the upgrade, with the new code on the old tables.
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = depends_on = None


def owner(**more):
    return sa.Column(
        "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **more
    )


def instant(name, nullable=True):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade():
    op.create_table(
        "breaks",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("trade_id", sa.Uuid, sa.ForeignKey("trades.id", ondelete="SET NULL")),
        sa.Column("symbol", sa.String(40), nullable=False),
        sa.Column("rule", sa.String(30), nullable=False),
        sa.Column("cause", sa.String(60), nullable=False),
        sa.Column("tranche", sa.Integer),
        sa.Column("limit_value", sa.Numeric),
        sa.Column("actual_value", sa.Numeric),
        instant("happened_at", nullable=False),
        sa.Column("retrospective", sa.Boolean, nullable=False),
        sa.Column("reason", sa.String(500)),
        instant("explained_at"),
        sa.Column("explained_actual", sa.Numeric),
        instant("found_at", nullable=False),
        instant("cleared_at"),
        sa.Column("seq", sa.BigInteger, sa.Identity(), nullable=False),
    )
    op.create_index("ix_breaks_owner_id", "breaks", ["owner_id"])
    op.create_index("ix_breaks_trade_id", "breaks", ["trade_id"])
    op.create_index(
        "uq_open_breaks",
        "breaks",
        ["trade_id", "rule", "cause"],
        unique=True,
        postgresql_where=sa.text("cleared_at IS NULL"),
    )
    op.create_table(
        "break_checks",
        owner(primary_key=True),
        instant("checked_at"),
        instant("failed_at"),
        sa.Column("error", sa.String(100)),
        sa.Column("unknown", sa.JSON, nullable=False),
    )
    op.create_table(
        "merged_stops",
        sa.Column(
            "stop_id",
            sa.Uuid,
            sa.ForeignKey("stop_events.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        owner(),
        sa.Column("from_tranche", sa.Uuid, nullable=False),
        sa.Column("into_tranche", sa.Uuid, nullable=False),
        instant("merged_at", nullable=False),
    )
    op.create_index("ix_merged_stops_owner_id", "merged_stops", ["owner_id"])


def downgrade():
    op.drop_table("merged_stops")
    op.drop_table("break_checks")
    op.drop_table("breaks")
