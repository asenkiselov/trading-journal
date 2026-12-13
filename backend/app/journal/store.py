"""Reads journal records. Every query is limited to one owner (D-030)."""

from dataclasses import replace

from sqlalchemy import func, select

from app.journal.grouping import Fill
from app.journal.models import FillAdjustment, FillRecord, StopEvent
from app.journal.results import Stop

OVERRIDABLE = ("quantity", "price", "commission", "executed_at")


def owned(model, owner_id):
    """The only way journal tables are queried."""
    return select(model).where(model.owner_id == owner_id)


def lock(db, owner_id, shared=False):
    """One owner's changes take turns, and reads never see one half done.

    Held until the transaction ends; take it before reading anything it protects.
    """
    take = func.pg_advisory_xact_lock_shared if shared else func.pg_advisory_xact_lock
    db.execute(select(take(func.hashtextextended(str(owner_id), 0))))


def position_of(row):
    return (row.broker, row.account, row.symbol)


def in_position(model, owner_id, position):
    broker, account, symbol = position
    return owned(model, owner_id).where(
        model.broker == broker, model.account == account, model.symbol == symbol
    )


def adjustments_by_fill(db, owner_id):
    found = {}
    query = owned(FillAdjustment, owner_id).order_by(FillAdjustment.seq)
    for row in db.scalars(query):
        found.setdefault(row.fill_id, []).append(row)
    return found


def as_fill(record, adjustments=()):
    """The fill as it counts: the original with later adjustments on top."""
    values = {name: getattr(record, name) for name in OVERRIDABLE}
    for adjustment in adjustments:
        for name in OVERRIDABLE:
            if getattr(adjustment, name) is not None:
                values[name] = getattr(adjustment, name)
    fill = Fill(
        id=record.id,
        broker=record.broker,
        account=record.account,
        symbol=record.symbol,
        instrument_type=record.instrument_type,
        side=record.side,
        execution_ref=record.execution_ref,
        order_ref=record.order_ref,
        **values,
    )
    return replace(fill, voided=record.voided_at is not None)


def load_fills(db, owner_id, position=None):
    query = in_position(FillRecord, owner_id, position) if position else owned(FillRecord, owner_id)
    adjustments = adjustments_by_fill(db, owner_id)
    return [as_fill(r, adjustments.get(r.id, ())) for r in db.scalars(query)]


def stop_history(db, owner_id):
    """{tranche row id: events, oldest first}"""
    found = {}
    query = owned(StopEvent, owner_id).order_by(StopEvent.seq)
    for row in db.scalars(query):
        found.setdefault(row.tranche_id, []).append(row)
    return found


def as_stop(event):
    return Stop(event.kind, event.price, event.effective_at, event.confirmed, event.estimated)
