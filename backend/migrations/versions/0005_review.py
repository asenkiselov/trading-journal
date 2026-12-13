"""Review: exit reasons, mistake tags, lessons and screenshots."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = depends_on = None

INSTANT = sa.DateTime(timezone=True)
STARTING_LISTS = {
    "exit_reasons": ["stopped out", "partial into strength", "sell rule", "discretionary"],
    "mistake_tags": ["chased entry", "oversized", "moved stop down", "ignored rule"],
}


def owner():
    return sa.Column(
        "owner_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def created():
    return sa.Column("created_at", INSTANT, server_default=sa.func.now(), nullable=False)


def upgrade():
    for table, names in STARTING_LISTS.items():
        op.create_table(
            table,
            sa.Column("id", sa.Uuid, primary_key=True),
            owner(),
            sa.Column("name", sa.String(60), nullable=False),
            sa.Column("retired_at", INSTANT, nullable=True),
            created(),
        )
        op.create_index(f"ix_{table}_owner_id", table, ["owner_id"])
        op.create_index(
            f"ix_{table}_owner_name", table, ["owner_id", sa.text("lower(name)")], unique=True
        )
        fill = sa.text(
            f"insert into {table} (id, owner_id, name) select gen_random_uuid(), id, :name "  # noqa: S608
            "from users"
        )
        for name in names:
            op.execute(fill.bindparams(name=name))

    op.add_column("trades", sa.Column("exit_reason_id", sa.Uuid, nullable=True))
    op.add_column("trades", sa.Column("lesson", sa.Text, server_default="", nullable=False))
    op.add_column("trades", sa.Column("reviewed_fills", sa.JSON, nullable=True))
    op.create_foreign_key(
        "trades_exit_reason_id_fkey", "trades", "exit_reasons", ["exit_reason_id"], ["id"]
    )
    op.create_index("ix_trades_exit_reason_id", "trades", ["exit_reason_id"])

    op.create_table(
        "trade_mistake_tags",
        sa.Column(
            "trade_id",
            sa.Uuid,
            sa.ForeignKey("trades.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("tag_id", sa.Uuid, sa.ForeignKey("mistake_tags.id"), primary_key=True),
        owner(),
    )
    op.create_index("ix_trade_mistake_tags_owner_id", "trade_mistake_tags", ["owner_id"])
    op.create_index("ix_trade_mistake_tags_tag_id", "trade_mistake_tags", ["tag_id"])

    op.create_table(
        "attachments",
        sa.Column("id", sa.Uuid, primary_key=True),
        owner(),
        # no cascade: a trade with a screenshot must never be removed by accident
        sa.Column("trade_id", sa.Uuid, sa.ForeignKey("trades.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(20), nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("seq", sa.BigInteger, sa.Identity(), nullable=False),
        created(),
    )
    op.create_index("ix_attachments_owner_id", "attachments", ["owner_id"])
    op.create_index("ix_attachments_trade_id", "attachments", ["trade_id"])


def downgrade():
    op.drop_table("attachments")
    op.drop_table("trade_mistake_tags")
    op.drop_index("ix_trades_exit_reason_id", "trades")
    op.drop_constraint("trades_exit_reason_id_fkey", "trades", type_="foreignkey")
    for column in ("exit_reason_id", "lesson", "reviewed_fills"):
        op.drop_column("trades", column)
    for table in STARTING_LISTS:
        op.drop_table(table)
