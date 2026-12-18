"""Daily price bars (Phase 10c; API-P1-001, D10c-1).

Only a new table: a backup is made before the upgrade, with the new code on the old tables.
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = depends_on = None

PRICE = sa.Numeric(18, 6)


def upgrade():
    op.create_table(
        "price_bars",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("symbol", sa.String(40), nullable=False),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("open", PRICE, nullable=False),
        sa.Column("high", PRICE, nullable=False),
        sa.Column("low", PRICE, nullable=False),
        sa.Column("close", PRICE, nullable=False),
        sa.Column("volume", sa.BigInteger, nullable=True),
        sa.Column("author", sa.String(80), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("owner_id", "symbol", "day", name="uq_price_bars_owner_symbol_day"),
    )
    op.create_index("ix_price_bars_owner_id", "price_bars", ["owner_id"])
    op.create_index("ix_price_bars_owner_symbol_day", "price_bars", ["owner_id", "symbol", "day"])


def downgrade():
    op.drop_table("price_bars")
