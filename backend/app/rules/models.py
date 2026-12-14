"""The user's settings for the checks. A saved limit set is never changed or deleted."""

import uuid
from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, ForeignKey, Identity, String, UniqueConstraint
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
