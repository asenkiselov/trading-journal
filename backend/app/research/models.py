"""Research and market updates from agents or the user (API-P0-006, 007; spec 7).

A version is never changed or deleted: an upload with the same key adds the next one. Files are
kept by content in the data folder under research/<owner>. `blocks` and `analysis_shares` are
there for the visual Market tab (8bc), so that phase needs no migration.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

CLOCK = text("clock_timestamp()")
SUBJECTS = ("ticker", "market")
TYPES = ("setup", "news", "sentiment", "review", "other", "market")
PERIODS = ("daily", "weekly")


def _id():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _owner():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


def _sequence():
    return mapped_column(BigInteger, Identity(), nullable=False)


def _among(column, values):
    return f"{column} in ({', '.join(repr(v) for v in values)})"


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (
        CheckConstraint(_among("subject", SUBJECTS), name="ck_analyses_subject"),
        CheckConstraint(_among("type", TYPES), name="ck_analyses_type"),
        CheckConstraint(
            "(subject = 'ticker' and symbol is not null and period is null and type <> 'market')"
            " or (subject = 'market' and symbol is null and type = 'market'"
            " and period is not null and period in ('daily', 'weekly'))",
            name="ck_analyses_shape",
        ),
        Index("uq_analyses_key", "owner_id", "key", unique=True),
        Index("ix_analyses_ticker", "owner_id", "ticker_key"),
    )

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    key: Mapped[str | None] = mapped_column(String(80))
    subject: Mapped[str] = mapped_column(String(6))
    symbol: Mapped[str | None] = mapped_column(String(40))
    ticker_key: Mapped[str | None] = mapped_column(String(40))
    type: Mapped[str] = mapped_column(String(9))
    period: Mapped[str | None] = mapped_column(String(6))
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plans.id", ondelete="SET NULL"))
    trade_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("trades.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(server_default=CLOCK)
    seq: Mapped[int] = _sequence()


class AnalysisVersion(Base):
    __tablename__ = "analysis_versions"
    __table_args__ = (Index("uq_analysis_versions_number", "analysis_id", "number", unique=True),)

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    day: Mapped[date] = mapped_column(Date)
    verdict: Mapped[str | None] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    markdown: Mapped[str] = mapped_column(Text)
    blocks: Mapped[dict | None] = mapped_column(JSON)
    author: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64))
    share_proposed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(server_default=CLOCK)
    seq: Mapped[int] = _sequence()


class AnalysisFile(Base):
    __tablename__ = "analysis_files"

    id: Mapped[uuid.UUID] = _id()
    owner_id: Mapped[uuid.UUID] = _owner()
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_versions.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(20))
    size: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    stored_name: Mapped[str] = mapped_column(String(200))


class AnalysisShare(Base):
    """A market update its owner chose to show every user (8bc)."""

    __tablename__ = "analysis_shares"

    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    owner_id: Mapped[uuid.UUID] = _owner()
    shared_at: Mapped[datetime] = mapped_column(server_default=CLOCK)
    shared_by: Mapped[str] = mapped_column(String(64))
