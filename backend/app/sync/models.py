"""Sync tables: what was asked for, what happened, and what the broker reported."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.journal.models import NUMBER
from app.models import Base


def _id():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _owner():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class ConnectionRow(Base):
    __tablename__ = "connections"
    __table_args__ = (UniqueConstraint("owner_id", "broker", name="uq_connections"),)

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    query_id: Mapped[str] = mapped_column(String(20))
    history_start: Mapped[date]
    token_expires: Mapped[date | None]
    requested_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("connections.id", ondelete="CASCADE"), index=True
    )
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(8))  # running, ok or failed
    requested_from: Mapped[date | None]
    period_from: Mapped[date | None]
    period_to: Mapped[date | None]
    counts: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    skipped: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    error: Mapped[str | None] = mapped_column(String(500))
    auth_failed: Mapped[bool] = mapped_column(default=False, server_default="false")
    # "service" (IBKR's web service) or "file" (a downloaded Flex file, SYNC-P1-001)
    source: Mapped[str] = mapped_column(String(8), default="service", server_default="service")


class SyncChange(Base):
    """What a report changed on a fill that was already stored."""

    __tablename__ = "sync_changes"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    fill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fills.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # changed, cancelled or restored
    old: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    new: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CashRow(Base):
    __tablename__ = "cash_items"
    __table_args__ = (
        UniqueConstraint("owner_id", "broker", "account", "reference", name="uq_cash"),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    account: Mapped[str] = mapped_column(String(32))
    reference: Mapped[str] = mapped_column(String(90))
    kind: Mapped[str] = mapped_column(String(10))
    day: Mapped[date]
    amount: Mapped[Decimal] = mapped_column(NUMBER)
    currency: Mapped[str] = mapped_column(String(3))
    rate_to_usd: Mapped[Decimal | None] = mapped_column(NUMBER)
    symbol: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(String(200))
    other_amount: Mapped[Decimal | None] = mapped_column(NUMBER)
    other_currency: Mapped[str | None] = mapped_column(String(3))
    fee: Mapped[Decimal | None] = mapped_column(NUMBER)
    fee_currency: Mapped[str | None] = mapped_column(String(3))
    report_day: Mapped[date]
    reported_at: Mapped[datetime]


class PositionRow(Base):
    __tablename__ = "open_positions"
    __table_args__ = (
        UniqueConstraint("owner_id", "broker", "account", "day", "symbol", name="uq_positions"),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    account: Mapped[str] = mapped_column(String(32))
    day: Mapped[date]
    symbol: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[Decimal] = mapped_column(NUMBER)
    mark_price: Mapped[Decimal] = mapped_column(NUMBER)
    reported_at: Mapped[datetime]


class AccountValue(Base):
    __tablename__ = "account_values"
    __table_args__ = (
        UniqueConstraint("owner_id", "broker", "account", "day", name="uq_account_values"),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    account: Mapped[str] = mapped_column(String(32))
    day: Mapped[date]
    total: Mapped[Decimal] = mapped_column(NUMBER)
    cash: Mapped[Decimal] = mapped_column(NUMBER)
    stock: Mapped[Decimal] = mapped_column(NUMBER)
    currency: Mapped[str] = mapped_column(String(3))
    dividend_accrual: Mapped[Decimal | None] = mapped_column(NUMBER)
    interest_accrual: Mapped[Decimal | None] = mapped_column(NUMBER)
    reported_at: Mapped[datetime]


class RateRow(Base):
    __tablename__ = "currency_rates"
    __table_args__ = (UniqueConstraint("owner_id", "currency", "day", name="uq_rates"),)

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    currency: Mapped[str] = mapped_column(String(3))
    day: Mapped[date]
    to_usd: Mapped[Decimal] = mapped_column(NUMBER)
    reported_at: Mapped[datetime]


# raised when the reader starts keeping something more; older reports are then read again
READER = 2


class RawReport(Base):
    """A report exactly as received, and the days it covers."""

    __tablename__ = "raw_reports"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    path: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64))
    accounts: Mapped[list] = mapped_column(JSON)
    period_from: Mapped[date]
    period_to: Mapped[date]
    generated_at: Mapped[datetime]
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
    reader_version: Mapped[int] = mapped_column(default=READER, server_default="1")
