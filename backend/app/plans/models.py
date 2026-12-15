"""Watchlist entries and their history, plans and their versions (PLAN-P0-001 to 003, 008).

A plan version is never changed or deleted. The database sets every time the rules depend on.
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
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

NUMBER = Numeric(20, 8)
CLOCK = text("clock_timestamp()")


def _id():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _owner():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


def _sequence():
    return mapped_column(BigInteger, Identity(), nullable=False)


class WatchlistEntry(Base):
    __tablename__ = "watchlist_entries"
    __table_args__ = (
        CheckConstraint("status in ('WATCH', 'NOT YET', 'NO')", name="ck_watchlist_status"),
        CheckConstraint("direction in ('long', 'short')", name="ck_watchlist_direction"),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    symbol: Mapped[str] = mapped_column(String(40))
    direction: Mapped[str] = mapped_column(String(5))
    status: Mapped[str] = mapped_column(String(7))
    pivot: Mapped[Decimal | None] = mapped_column(NUMBER)
    alert_price: Mapped[Decimal | None] = mapped_column(NUMBER)
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    entry_date: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    seq: Mapped[int] = _sequence()


class WatchlistChange(Base):
    """What one save changed: the values before and after, as they are sent."""

    __tablename__ = "watchlist_changes"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    entry_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("watchlist_entries.id", ondelete="CASCADE"), index=True
    )
    old: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    new: Mapped[dict] = mapped_column(JSON)
    author: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=CLOCK)
    seq: Mapped[int] = _sequence()


class Plan(Base):
    """A planned trade. Agent plans (author "agent:...") count only once accepted (D-031)."""

    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint("direction in ('long', 'short')", name="ck_plans_direction"),
        CheckConstraint("link_kind in ('auto', 'user')", name="ck_plans_link_kind"),
        Index(
            "uq_plans_trade", "trade_id", unique=True, postgresql_where=text("trade_id IS NOT NULL")
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    account: Mapped[str] = mapped_column(String(32))
    symbol: Mapped[str] = mapped_column(String(40))
    direction: Mapped[str] = mapped_column(String(5))
    # PLAN-P0-003: set by the database, never sent
    identified_at: Mapped[datetime] = mapped_column(server_default=CLOCK)
    author: Mapped[str] = mapped_column(String(64))
    accepted_at: Mapped[datetime | None]
    cancelled_at: Mapped[datetime | None]
    trade_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("trades.id", ondelete="SET NULL"))
    link_kind: Mapped[str | None] = mapped_column(String(4))
    # a rebuild joined its trade into this one; the next linking decides if it stays (D8a-7)
    pending_trade_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("trades.id", ondelete="SET NULL")
    )
    linked_at: Mapped[datetime | None]
    # once linked, a plan is frozen for good (PLAN-P0-008)
    ever_linked: Mapped[bool] = mapped_column(default=False, server_default="false")
    # let go by the user, or by a voided trade: the app does not hand it to another trade
    released: Mapped[bool] = mapped_column(default=False, server_default="false")
    seq: Mapped[int] = _sequence()

    @property
    def by_agent(self):
        return self.author.startswith("agent:")


class PlanVersion(Base):
    """One saved state of a plan, with the size and what it was worked out from."""

    __tablename__ = "plan_versions"
    __table_args__ = (
        CheckConstraint("verdict in ('FAIL', 'CONDITIONAL_PASS')", name="ck_plan_versions_verdict"),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), index=True
    )
    setup_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("setups.id"))
    setup_text: Mapped[str | None] = mapped_column(String(120))
    entry: Mapped[Decimal] = mapped_column(NUMBER)
    stop: Mapped[Decimal] = mapped_column(NUMBER)
    verdict: Mapped[str] = mapped_column(String(16))
    conditions: Mapped[str] = mapped_column(Text, default="", server_default="")
    analysis_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    account_value: Mapped[Decimal | None] = mapped_column(NUMBER)
    risk_limit: Mapped[Decimal | None] = mapped_column(NUMBER)
    position_limit: Mapped[Decimal | None] = mapped_column(NUMBER)
    shares: Mapped[int | None] = mapped_column(BigInteger)
    risk: Mapped[Decimal | None] = mapped_column(NUMBER)
    target_2r: Mapped[Decimal | None] = mapped_column(NUMBER)
    target_3r: Mapped[Decimal | None] = mapped_column(NUMBER)
    size_reason: Mapped[str | None] = mapped_column(String(80))
    author: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=CLOCK)
    seq: Mapped[int] = _sequence()


class PlanStart(Base):
    """From when a trade needs a linked plan; earlier trades keep the setup rule (D8a-1)."""

    __tablename__ = "plan_starts"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    since: Mapped[datetime]


class PlanRefusal(Base):
    """The user chose no plan for this trade: none is linked to it automatically again."""

    __tablename__ = "plan_refusals"

    trade_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trades.id", ondelete="CASCADE"), primary_key=True
    )
    owner_id: Mapped[uuid.UUID] = _owner()
