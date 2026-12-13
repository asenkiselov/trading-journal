"""Sync: connections, runs, broker records and what a report can change on a fill."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = depends_on = None

NUMBER = sa.Numeric(20, 8)
INSTANT = sa.DateTime(timezone=True)
TABLES = [
    "connections",
    "sync_runs",
    "sync_changes",
    "cash_items",
    "open_positions",
    "account_values",
    "currency_rates",
    "raw_reports",
]
SYMBOLS = ["fills", "borrow_fees", "trades", "tranches"]


def column(name, kind, **options):
    return sa.Column(name, kind, nullable=False, **options)


def optional(name, kind):
    return sa.Column(name, kind, nullable=True)


def base():
    return [
        column("id", sa.Uuid(), primary_key=True),
        column("owner_id", sa.Uuid()),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
    ]


def now(name):
    return column(name, INSTANT, server_default=sa.func.now())


def record():
    return [column("broker", sa.String(20)), column("account", sa.String(32))]


def upgrade():
    op.create_table(
        "connections",
        *base(),
        column("broker", sa.String(20)),
        column("query_id", sa.String(20)),
        column("history_start", sa.Date()),
        optional("token_expires", sa.Date()),
        optional("requested_at", INSTANT),
        now("created_at"),
        sa.UniqueConstraint("owner_id", "broker", name="uq_connections"),
    )
    op.create_table(
        "sync_runs",
        *base(),
        column("connection_id", sa.Uuid()),
        column("started_at", INSTANT),
        optional("finished_at", INSTANT),
        column("status", sa.String(8)),
        optional("requested_from", sa.Date()),
        optional("period_from", sa.Date()),
        optional("period_to", sa.Date()),
        optional("counts", sa.JSON()),
        optional("skipped", sa.JSON()),
        optional("error", sa.String(500)),
        column("auth_failed", sa.Boolean(), server_default="false"),
        sa.ForeignKeyConstraint(["connection_id"], ["connections.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_sync_runs_connection_id", "sync_runs", ["connection_id"])
    op.create_table(
        "sync_changes",
        *base(),
        column("fill_id", sa.Uuid()),
        column("kind", sa.String(10)),
        optional("old", sa.JSON()),
        optional("new", sa.JSON()),
        now("created_at"),
        sa.ForeignKeyConstraint(["fill_id"], ["fills.id"]),
    )
    op.create_index("ix_sync_changes_fill_id", "sync_changes", ["fill_id"])
    op.create_table(
        "cash_items",
        *base(),
        *record(),
        column("reference", sa.String(90)),
        column("kind", sa.String(10)),
        column("day", sa.Date()),
        column("amount", NUMBER),
        column("currency", sa.String(3)),
        optional("rate_to_usd", NUMBER),
        column("symbol", sa.String(40)),
        column("description", sa.String(200)),
        optional("other_amount", NUMBER),
        optional("other_currency", sa.String(3)),
        optional("fee", NUMBER),
        column("report_day", sa.Date()),
        column("reported_at", INSTANT),
        sa.UniqueConstraint("owner_id", "broker", "account", "reference", name="uq_cash"),
    )
    op.create_table(
        "open_positions",
        *base(),
        *record(),
        column("day", sa.Date()),
        column("symbol", sa.String(40)),
        column("quantity", NUMBER),
        column("mark_price", NUMBER),
        column("reported_at", INSTANT),
        sa.UniqueConstraint("owner_id", "broker", "account", "day", "symbol", name="uq_positions"),
    )
    op.create_table(
        "account_values",
        *base(),
        *record(),
        column("day", sa.Date()),
        column("total", NUMBER),
        column("cash", NUMBER),
        column("stock", NUMBER),
        column("currency", sa.String(3)),
        column("reported_at", INSTANT),
        sa.UniqueConstraint("owner_id", "broker", "account", "day", name="uq_account_values"),
    )
    op.create_table(
        "currency_rates",
        *base(),
        column("currency", sa.String(3)),
        column("day", sa.Date()),
        column("to_usd", NUMBER),
        column("reported_at", INSTANT),
        sa.UniqueConstraint("owner_id", "currency", "day", name="uq_rates"),
    )
    op.create_table(
        "raw_reports",
        *base(),
        column("broker", sa.String(20)),
        column("path", sa.String(200)),
        column("sha256", sa.String(64)),
        column("accounts", sa.JSON()),
        column("period_from", sa.Date()),
        column("period_to", sa.Date()),
        column("generated_at", INSTANT),
        now("received_at"),
    )
    for table in TABLES:
        op.create_index(f"ix_{table}_owner_id", table, ["owner_id"])

    op.add_column("fills", optional("report_day", sa.Date()))
    op.add_column("fills", optional("reported_at", INSTANT))
    op.add_column("fills", optional("cancelled_at", INSTANT))
    op.add_column("fills", optional("void_reason", sa.String(500)))
    op.add_column("borrow_fees", optional("reported_at", INSTANT))
    # option symbols are longer than stock tickers
    for table in SYMBOLS:
        op.alter_column(table, "symbol", type_=sa.String(40))


def downgrade():
    for table in SYMBOLS:
        op.alter_column(table, "symbol", type_=sa.String(20))
    op.drop_column("borrow_fees", "reported_at")
    for name in ("void_reason", "cancelled_at", "reported_at", "report_day"):
        op.drop_column("fills", name)
    for table in reversed(TABLES):
        op.drop_table(table)
