"""Agent keys and agent entries (API-P0-002, 010, 012).

A key is kept only as a hash. An agent entry is a value an agent offers for a blank field; the
record itself changes only when the user confirms it.
"""

import uuid
from datetime import datetime

from sqlalchemy import JSON, BigInteger, ForeignKey, Identity, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

CLOCK = text("clock_timestamp()")
NAME_PATTERN = r"^[a-z0-9][a-z0-9-]{0,31}$"


def _id():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _owner():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


def _sequence():
    return mapped_column(BigInteger, Identity(), nullable=False)


class AgentKey(Base):
    __tablename__ = "agent_keys"
    __table_args__ = (Index("uq_agent_keys_name", "owner_id", "name", unique=True),)

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    name: Mapped[str] = mapped_column(String(32))
    prefix: Mapped[str] = mapped_column(String(8))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(server_default=CLOCK)
    last_used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]
    seq: Mapped[int] = _sequence()

    @property
    def author(self):
        return f"agent:{self.name}"


class AgentEntry(Base):
    __tablename__ = "agent_entries"
    __table_args__ = (
        # one value waits per field at a time
        Index(
            "uq_agent_entries_trade",
            "trade_id",
            "field",
            unique=True,
            postgresql_where=text("decided_at IS NULL AND trade_id IS NOT NULL"),
        ),
        Index(
            "uq_agent_entries_symbol",
            "owner_id",
            "symbol",
            "field",
            unique=True,
            postgresql_where=text("decided_at IS NULL AND symbol IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    trade_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("trades.id", ondelete="SET NULL"), index=True
    )
    symbol: Mapped[str | None] = mapped_column(String(40))  # for a sector, as bans spell it
    field: Mapped[str] = mapped_column(String(12))
    value: Mapped[dict] = mapped_column(JSON)
    author: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=CLOCK)
    decided_at: Mapped[datetime | None]
    decision: Mapped[str | None] = mapped_column(String(9))  # confirmed, replaced, rejected, stale
    decided_by: Mapped[str | None] = mapped_column(String(64))
    seq: Mapped[int] = _sequence()
