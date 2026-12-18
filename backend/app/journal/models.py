"""Journal tables. Stop events are never changed or deleted, nor are fills by the user.

Only sync updates a fill, when the broker's report does, and it logs the change.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

NUMBER = Numeric(20, 8)


def _id():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _owner():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


def _sequence():
    # the order of entry; clocks can step backwards, this cannot
    return mapped_column(BigInteger, Identity(), nullable=False)


def _created():
    return mapped_column(server_default=func.now())


class Setup(Base):
    __tablename__ = "setups"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    name: Mapped[str] = mapped_column(String(60))
    retired_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = _created()


Index("ix_setups_owner_name", Setup.owner_id, func.lower(Setup.name), unique=True)


class ExitReason(Base):
    __tablename__ = "exit_reasons"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    name: Mapped[str] = mapped_column(String(60))
    retired_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = _created()


Index("ix_exit_reasons_owner_name", ExitReason.owner_id, func.lower(ExitReason.name), unique=True)


class MistakeTag(Base):
    __tablename__ = "mistake_tags"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    name: Mapped[str] = mapped_column(String(60))
    retired_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = _created()


Index("ix_mistake_tags_owner_name", MistakeTag.owner_id, func.lower(MistakeTag.name), unique=True)

# what a new account starts with; the user changes them as they like
STARTING_LISTS = {
    ExitReason: ["stopped out", "partial into strength", "sell rule", "discretionary"],
    MistakeTag: ["chased entry", "oversized", "moved stop down", "ignored rule"],
}


class FillRecord(Base):
    __tablename__ = "fills"
    __table_args__ = (
        UniqueConstraint("owner_id", "broker", "account", "execution_ref", name="uq_fills_ref"),
        CheckConstraint("quantity > 0 and price > 0", name="ck_fills_positive"),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    account: Mapped[str] = mapped_column(String(32))
    symbol: Mapped[str] = mapped_column(String(40))
    instrument_type: Mapped[str] = mapped_column(String(10))
    multiplier: Mapped[Decimal] = mapped_column(NUMBER, default=Decimal(1), server_default="1")
    side: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[Decimal] = mapped_column(NUMBER)
    price: Mapped[Decimal] = mapped_column(NUMBER)
    commission: Mapped[Decimal] = mapped_column(NUMBER)
    currency: Mapped[str] = mapped_column(String(3), default="USD", server_default="USD")
    executed_at: Mapped[datetime]
    execution_ref: Mapped[str] = mapped_column(String(80))
    order_ref: Mapped[str | None] = mapped_column(String(80))
    source: Mapped[str] = mapped_column(String(6))  # "synced" or "manual"
    voided_at: Mapped[datetime | None]
    void_trade_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    void_reason: Mapped[str | None] = mapped_column(String(500))
    # set by sync: the broker's day, when its latest report was made, and a cancellation
    report_day: Mapped[date | None]
    reported_at: Mapped[datetime | None]
    cancelled_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = _created()


class FillAdjustment(Base):
    """A correction shown beside the original; empty values are unchanged."""

    __tablename__ = "fill_adjustments"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    fill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fills.id"), index=True)
    quantity: Mapped[Decimal | None] = mapped_column(NUMBER)
    price: Mapped[Decimal | None] = mapped_column(NUMBER)
    commission: Mapped[Decimal | None] = mapped_column(NUMBER)
    executed_at: Mapped[datetime | None]
    reason: Mapped[str] = mapped_column(String(500))
    seq: Mapped[int] = _sequence()
    created_at: Mapped[datetime] = _created()


class BorrowFeeRow(Base):
    __tablename__ = "borrow_fees"
    __table_args__ = (
        UniqueConstraint("owner_id", "broker", "account", "symbol", "fee_date", name="uq_borrow"),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    account: Mapped[str] = mapped_column(String(32))
    symbol: Mapped[str] = mapped_column(String(40))
    fee_date: Mapped[date]
    amount: Mapped[Decimal] = mapped_column(NUMBER)
    reported_at: Mapped[datetime | None]


class TradeRow(Base):
    """A trade's identity and what the user added. Its figures are worked out from fills."""

    __tablename__ = "trades"
    __table_args__ = (
        UniqueConstraint(
            "owner_id",
            "opening_fill_id",
            "opening_part",
            name="uq_trades_opening",
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    account: Mapped[str] = mapped_column(String(32))
    symbol: Mapped[str] = mapped_column(String(40))
    direction: Mapped[str] = mapped_column(String(5))
    opening_fill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fills.id"))
    opening_part: Mapped[int]
    # the fill the trade was first seen with; it decides where the user's entries stay
    anchor_fill_id: Mapped[uuid.UUID]
    setup_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("setups.id"), index=True)
    setup_author: Mapped[str | None] = mapped_column(String(64))
    setup_confirmed: Mapped[bool] = mapped_column(default=False, server_default="false")
    no_plan: Mapped[bool] = mapped_column(default=False, server_default="false")
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    exit_reason_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("exit_reasons.id"), index=True
    )
    lesson: Mapped[str] = mapped_column(Text, default="", server_default="")
    # the executions as they were when the review was last saved
    reviewed_fills: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    conflict: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    voided_at: Mapped[datetime | None]
    void_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = _created()


class TradeMistakeTag(Base):
    __tablename__ = "trade_mistake_tags"

    trade_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trades.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mistake_tags.id"), primary_key=True, index=True
    )
    owner_id: Mapped[uuid.UUID] = _owner()


class Attachment(Base):
    """A screenshot; the image itself is a file under the data folder."""

    __tablename__ = "attachments"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    trade_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trades.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(20))
    size: Mapped[int]
    content_hash: Mapped[str] = mapped_column(String(64))
    seq: Mapped[int] = _sequence()
    created_at: Mapped[datetime] = _created()


class TrancheRow(Base):
    """An entry or add, recognised by the fills it holds."""

    __tablename__ = "tranches"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    # empty while the entry is not part of any trade but still has stops
    trade_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("trades.id", ondelete="SET NULL"), index=True
    )
    broker: Mapped[str] = mapped_column(String(20))
    account: Mapped[str] = mapped_column(String(32))
    symbol: Mapped[str] = mapped_column(String(40))
    fill_ids: Mapped[list[str]] = mapped_column(JSON)
    position: Mapped[int]


class GroupingChoice(Base):
    """The trader's merge or split: the fill joins this tranche key instead of its order's
    (TRD-P1-001, D10da-1). The fill itself never changes."""

    __tablename__ = "grouping_choices"
    __table_args__ = (UniqueConstraint("fill_id", name="uq_grouping_choices_fill"),)

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    fill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fills.id", ondelete="CASCADE"))
    group_key: Mapped[str] = mapped_column(String(80))
    author: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = _created()


class StopEvent(Base):
    __tablename__ = "stop_events"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    tranche_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tranches.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # original, move or correction
    price: Mapped[Decimal] = mapped_column(NUMBER)
    effective_at: Mapped[datetime]
    author: Mapped[str] = mapped_column(String(64))
    confirmed: Mapped[bool] = mapped_column(default=True, server_default="true")
    estimated: Mapped[bool] = mapped_column(default=False, server_default="false")
    reason: Mapped[str | None] = mapped_column(String(500))
    seq: Mapped[int] = _sequence()
    created_at: Mapped[datetime] = _created()
