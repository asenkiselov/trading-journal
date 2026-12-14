"""Capital ledger: accruals, FX fee currency, manual cash items and their matches."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = depends_on = None

NUMBER = sa.Numeric(20, 8)


def owner():
    return sa.Column(
        "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def upgrade():
    op.add_column("cash_items", sa.Column("fee_currency", sa.String(3)))
    op.add_column("account_values", sa.Column("dividend_accrual", NUMBER))
    op.add_column("account_values", sa.Column("interest_accrual", NUMBER))
    op.add_column(
        "raw_reports", sa.Column("reader_version", sa.Integer, server_default="1", nullable=False)
    )
    op.create_table(
        "manual_cash",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column("broker", sa.String(20), nullable=False),
        sa.Column("account", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("amount", NUMBER, nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("note", sa.String(500), server_default="", nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_manual_cash_owner_id", "manual_cash", ["owner_id"])
    op.create_table(
        "cash_matches",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        sa.Column(
            "manual_id",
            sa.Uuid,
            sa.ForeignKey("manual_cash.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reference", sa.String(90), nullable=False),
        sa.Column("same", sa.Boolean, nullable=False),
        sa.UniqueConstraint("owner_id", "manual_id", "reference", name="uq_cash_matches"),
    )
    op.create_index("ix_cash_matches_owner_id", "cash_matches", ["owner_id"])
    op.create_index("ix_cash_matches_manual_id", "cash_matches", ["manual_id"])


def downgrade():
    op.drop_table("cash_matches")
    op.drop_table("manual_cash")
    op.drop_column("raw_reports", "reader_version")
    op.drop_column("account_values", "interest_accrual")
    op.drop_column("account_values", "dividend_accrual")
    op.drop_column("cash_items", "fee_currency")
