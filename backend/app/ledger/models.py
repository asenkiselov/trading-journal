"""Cash items added by hand, and what the user said about look-alikes.

They are kept apart from the synced items, so that a sync can never change or delete them.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.journal.models import NUMBER
from app.models import Base


def _id():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _owner():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class ManualCash(Base):
    __tablename__ = "manual_cash"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    broker: Mapped[str] = mapped_column(String(20))
    account: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(10))
    day: Mapped[date]
    amount: Mapped[Decimal] = mapped_column(NUMBER)
    currency: Mapped[str] = mapped_column(String(3))
    note: Mapped[str] = mapped_column(String(500), default="", server_default="")
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CashMatch(Base):
    __tablename__ = "cash_matches"
    __table_args__ = (
        UniqueConstraint("owner_id", "manual_id", "reference", name="uq_cash_matches"),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    manual_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("manual_cash.id", ondelete="CASCADE"), index=True
    )
    # the synced item's own reference; its row can be replaced by a later report
    reference: Mapped[str] = mapped_column(String(90))
    same: Mapped[bool]
