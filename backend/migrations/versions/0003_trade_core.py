"""setups, fills, adjustments, borrow fees, trades, tranches and stop events"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"

INSTANT = sa.DateTime(timezone=True)
NUMBER = sa.Numeric(20, 8)
TABLES = [
    "setups",
    "fills",
    "fill_adjustments",
    "borrow_fees",
    "trades",
    "tranches",
    "stop_events",
]


def column(name, kind, **kwargs):
    kwargs.setdefault("nullable", False)
    return sa.Column(name, kind, **kwargs)


def optional(name, kind):
    return sa.Column(name, kind, nullable=True)


def base():
    return [
        column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
    ]


def sequence():
    return sa.Column("seq", sa.BigInteger(), sa.Identity(), nullable=False)


def created():
    return column("created_at", INSTANT, server_default=sa.func.now())


def position():
    return [
        column("broker", sa.String(20)),
        column("account", sa.String(32)),
        column("symbol", sa.String(20)),
    ]


def upgrade():
    op.create_table(
        "setups",
        *base(),
        column("name", sa.String(60)),
        optional("retired_at", INSTANT),
        created(),
    )
    op.create_index(
        "ix_setups_owner_name", "setups", ["owner_id", sa.text("lower(name)")], unique=True
    )
    op.create_table(
        "fills",
        *base(),
        *position(),
        column("instrument_type", sa.String(10)),
        column("multiplier", NUMBER, server_default="1"),
        column("side", sa.String(4)),
        column("quantity", NUMBER),
        column("price", NUMBER),
        column("commission", NUMBER),
        column("currency", sa.String(3), server_default="USD"),
        column("executed_at", INSTANT),
        column("execution_ref", sa.String(80)),
        optional("order_ref", sa.String(80)),
        column("source", sa.String(6)),
        optional("voided_at", INSTANT),
        optional("void_trade_id", sa.Uuid()),
        created(),
        sa.UniqueConstraint("owner_id", "broker", "account", "execution_ref", name="uq_fills_ref"),
        sa.CheckConstraint("quantity > 0 and price > 0", name="ck_fills_positive"),
    )
    op.create_index("ix_fills_void_trade_id", "fills", ["void_trade_id"])
    op.create_table(
        "fill_adjustments",
        *base(),
        column("fill_id", sa.Uuid()),
        optional("quantity", NUMBER),
        optional("price", NUMBER),
        optional("commission", NUMBER),
        optional("executed_at", INSTANT),
        column("reason", sa.String(500)),
        sequence(),
        created(),
        sa.ForeignKeyConstraint(["fill_id"], ["fills.id"]),
    )
    op.create_index("ix_fill_adjustments_fill_id", "fill_adjustments", ["fill_id"])
    op.create_table(
        "borrow_fees",
        *base(),
        *position(),
        column("fee_date", sa.Date()),
        column("amount", NUMBER),
        sa.UniqueConstraint(
            "owner_id", "broker", "account", "symbol", "fee_date", name="uq_borrow"
        ),
    )
    op.create_table(
        "trades",
        *base(),
        *position(),
        column("direction", sa.String(5)),
        column("opening_fill_id", sa.Uuid()),
        column("opening_part", sa.Integer()),
        column("anchor_fill_id", sa.Uuid()),
        optional("setup_id", sa.Uuid()),
        optional("setup_author", sa.String(64)),
        column("setup_confirmed", sa.Boolean(), server_default="false"),
        column("no_plan", sa.Boolean(), server_default="false"),
        column("notes", sa.Text(), server_default=""),
        optional("conflict", sa.JSON()),
        optional("voided_at", INSTANT),
        optional("void_reason", sa.String(500)),
        created(),
        sa.ForeignKeyConstraint(["opening_fill_id"], ["fills.id"]),
        sa.ForeignKeyConstraint(["setup_id"], ["setups.id"]),
        sa.UniqueConstraint(
            "owner_id",
            "opening_fill_id",
            "opening_part",
            name="uq_trades_opening",
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    op.create_index("ix_trades_setup_id", "trades", ["setup_id"])
    op.create_table(
        "tranches",
        *base(),
        optional("trade_id", sa.Uuid()),
        *position(),
        column("fill_ids", sa.JSON()),
        column("position", sa.Integer()),
        sa.ForeignKeyConstraint(["trade_id"], ["trades.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_tranches_trade_id", "tranches", ["trade_id"])
    op.create_table(
        "stop_events",
        *base(),
        column("tranche_id", sa.Uuid()),
        column("kind", sa.String(10)),
        column("price", NUMBER),
        column("effective_at", INSTANT),
        column("author", sa.String(64)),
        column("confirmed", sa.Boolean(), server_default="true"),
        column("estimated", sa.Boolean(), server_default="false"),
        optional("reason", sa.String(500)),
        sequence(),
        created(),
        sa.ForeignKeyConstraint(["tranche_id"], ["tranches.id"]),
    )
    op.create_index("ix_stop_events_tranche_id", "stop_events", ["tranche_id"])
    for table in TABLES:
        op.create_index(f"ix_{table}_owner_id", table, ["owner_id"])


def downgrade():
    for table in reversed(TABLES):
        op.drop_table(table)
