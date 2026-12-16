"""Research and market updates: analyses, their versions and files, and shares.

Only new tables: a backup is made before the upgrade, with the new code on the old tables.
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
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
        "analyses",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("key", sa.String(80)),
        sa.Column("subject", sa.String(6), nullable=False),
        sa.Column("symbol", sa.String(40)),
        sa.Column("ticker_key", sa.String(40)),
        sa.Column("type", sa.String(9), nullable=False),
        sa.Column("period", sa.String(6)),
        sa.Column("plan_id", sa.Uuid, sa.ForeignKey("plans.id", ondelete="SET NULL")),
        sa.Column("trade_id", sa.Uuid, sa.ForeignKey("trades.id", ondelete="SET NULL")),
        instant("created_at", False, server_default=CLOCK),
        seq(),
        sa.CheckConstraint("subject in ('ticker', 'market')", name="ck_analyses_subject"),
        sa.CheckConstraint(
            "type in ('setup', 'news', 'sentiment', 'review', 'other', 'market')",
            name="ck_analyses_type",
        ),
        sa.CheckConstraint(
            "(subject = 'ticker' and symbol is not null and period is null and type <> 'market')"
            " or (subject = 'market' and symbol is null and type = 'market'"
            " and period is not null and period in ('daily', 'weekly'))",
            name="ck_analyses_shape",
        ),
    )
    op.create_index("ix_analyses_owner_id", "analyses", ["owner_id"])
    op.create_index("uq_analyses_key", "analyses", ["owner_id", "key"], unique=True)
    op.create_index("ix_analyses_ticker", "analyses", ["owner_id", "ticker_key"])
    op.create_table(
        "analysis_versions",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column(
            "analysis_id",
            sa.Uuid,
            sa.ForeignKey("analyses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("verdict", sa.String(40)),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("markdown", sa.Text, nullable=False),
        sa.Column("blocks", sa.JSON),
        sa.Column("author", sa.String(64), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("share_proposed", sa.Boolean, nullable=False, server_default="false"),
        instant("created_at", False, server_default=CLOCK),
        seq(),
    )
    op.create_index("ix_analysis_versions_owner_id", "analysis_versions", ["owner_id"])
    op.create_index("ix_analysis_versions_analysis_id", "analysis_versions", ["analysis_id"])
    op.create_index(
        "uq_analysis_versions_number", "analysis_versions", ["analysis_id", "number"], unique=True
    )
    op.create_table(
        "analysis_files",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column(
            "version_id",
            sa.Uuid,
            sa.ForeignKey("analysis_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(20), nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("stored_name", sa.String(200), nullable=False),
    )
    op.create_index("ix_analysis_files_owner_id", "analysis_files", ["owner_id"])
    op.create_index("ix_analysis_files_version_id", "analysis_files", ["version_id"])
    op.create_table(
        "analysis_shares",
        sa.Column(
            "analysis_id",
            sa.Uuid,
            sa.ForeignKey("analyses.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        owner(),
        instant("shared_at", False, server_default=CLOCK),
        sa.Column("shared_by", sa.String(64), nullable=False),
    )
    op.create_index("ix_analysis_shares_owner_id", "analysis_shares", ["owner_id"])


def downgrade():
    for table in ("analysis_shares", "analysis_files", "analysis_versions", "analyses"):
        op.drop_table(table)
