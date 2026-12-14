"""Discipline rules: dated limit sets, banned tickers and sectors."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = depends_on = None


def owner():
    return sa.Column(
        "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def upgrade():
    op.create_table(
        "limit_sets",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("active", sa.String(8), nullable=False),
        sa.Column("drawdown", sa.JSON, nullable=False),
        sa.Column("normal", sa.JSON, nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seq", sa.BigInteger, sa.Identity(), nullable=False),
    )
    op.create_index("ix_limit_sets_owner_id", "limit_sets", ["owner_id"])
    op.create_table(
        "ticker_bans",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("symbol", sa.String(40), nullable=False),
        sa.Column("from_date", sa.Date, nullable=False),
        sa.Column("until_date", sa.Date, nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("seq", sa.BigInteger, sa.Identity(), nullable=False),
    )
    op.create_index("ix_ticker_bans_owner_id", "ticker_bans", ["owner_id"])
    op.create_table(
        "ticker_sectors",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("symbol", sa.String(40), nullable=False),
        sa.Column("sector", sa.String(60), nullable=False),
        sa.UniqueConstraint("owner_id", "symbol", name="uq_ticker_sectors"),
    )
    op.create_index("ix_ticker_sectors_owner_id", "ticker_sectors", ["owner_id"])


def downgrade():
    op.drop_table("ticker_sectors")
    op.drop_table("ticker_bans")
    op.drop_table("limit_sets")
