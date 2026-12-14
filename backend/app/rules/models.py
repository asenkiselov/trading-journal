"""The user's settings for the checks, and the breaks found with them.

A saved limit set is never changed or deleted.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


def _id():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _owner():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class LimitSet(Base):
    """Both tiers as they were saved, and which one is active. Limits are kept as text."""

    __tablename__ = "limit_sets"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    active: Mapped[str] = mapped_column(String(8))  # drawdown or normal
    drawdown: Mapped[dict] = mapped_column(JSON)
    normal: Mapped[dict] = mapped_column(JSON)
    saved_at: Mapped[datetime]
    # the order of saving; clocks can step backwards, this cannot
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)


class TickerBan(Base):
    """A ticker not to trade. Nothing changes after saving, but it can be ended early, once."""

    __tablename__ = "ticker_bans"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    symbol: Mapped[str] = mapped_column(String(40))
    from_date: Mapped[date]
    until_date: Mapped[date]  # the last day of the ban
    reason: Mapped[str] = mapped_column(String(500))
    saved_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)


class TickerSector(Base):
    __tablename__ = "ticker_sectors"
    __table_args__ = (UniqueConstraint("owner_id", "symbol", name="uq_ticker_sectors"),)

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    symbol: Mapped[str] = mapped_column(String(40))  # as bans.ticker_key spells it
    sector: Mapped[str] = mapped_column(String(60))


class BreakRow(Base):
    """One broken rule. It is never deleted once the user has written a reason."""

    __tablename__ = "breaks"
    __table_args__ = (
        Index(
            "uq_open_breaks",
            "trade_id",
            "rule",
            "cause",
            unique=True,
            postgresql_where=text("cleared_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    # empty when the trade is gone; the break stays in the history
    trade_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("trades.id", ondelete="SET NULL"), index=True
    )
    symbol: Mapped[str] = mapped_column(String(40))
    rule: Mapped[str] = mapped_column(String(30))
    cause: Mapped[str] = mapped_column(String(60))  # as facts.Check says
    tranche: Mapped[int | None]  # which entry (0) or add, for showing
    limit_value: Mapped[Decimal | None] = mapped_column(Numeric)
    actual_value: Mapped[Decimal | None] = mapped_column(Numeric)
    happened_at: Mapped[datetime]
    retrospective: Mapped[bool]
    reason: Mapped[str | None] = mapped_column(String(500))
    explained_at: Mapped[datetime | None]  # when the first reason was written
    explained_actual: Mapped[Decimal | None] = mapped_column(Numeric)  # what it was about
    found_at: Mapped[datetime]
    cleared_at: Mapped[datetime | None]
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)


class BreakCheck(Base):
    """How the last check of one owner's journal went."""

    __tablename__ = "break_checks"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    checked_at: Mapped[datetime | None]  # the last one that worked
    failed_at: Mapped[datetime | None]  # set while the breaks may be out of date
    error: Mapped[str | None] = mapped_column(String(100))
    unknown: Mapped[list] = mapped_column(JSON)  # trades with checks that cannot be done


class MergedStop(Base):
    """A stop that came to its entry from another one, when the two became one."""

    __tablename__ = "merged_stops"

    stop_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stop_events.id", ondelete="CASCADE"), primary_key=True
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    from_tranche: Mapped[uuid.UUID]  # no longer exists
    into_tranche: Mapped[uuid.UUID]  # may since have been merged into another itself
    merged_at: Mapped[datetime]
