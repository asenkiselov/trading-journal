"""Breaks stay with what they are about when corrected fills regroup the trades.

Only used while trades are rebuilt, under the owner lock.
"""

from datetime import UTC, datetime

from sqlalchemy import select, true

from app.journal.models import StopEvent, TrancheRow
from app.journal.store import owned
from app.models import now
from app.rules.models import BreakRow

_NEVER = datetime.max.replace(tzinfo=UTC)


def entry_cause(tranche_id):
    return f"entry:{tranche_id}"


def has_reason(db, owner_id, *where):
    """Did the user explain a break of this trade or entry? Then it must be found again."""
    query = owned(BreakRow, owner_id).where(BreakRow.reason.is_not(None), *where)
    return db.scalars(query.limit(1)).first() is not None


def merge_trades(db, owner_id, old_id, new_id):
    moving = db.scalars(owned(BreakRow, owner_id).where(BreakRow.trade_id == old_id)).all()
    _move(db, owner_id, [(row, new_id, row.cause) for row in moving])


def merge_entries(db, owner_id, old_id, new_id, trade_id):
    query = owned(BreakRow, owner_id).where(BreakRow.cause == entry_cause(old_id))
    _move(db, owner_id, [(r, trade_id, entry_cause(new_id)) for r in db.scalars(query).all()])


def _move(db, owner_id, moves):
    """Where the same break is already open, the one explained first stays open."""
    for row, trade_id, cause in moves:
        if row.cleared_at is None:
            same = owned(BreakRow, owner_id).where(
                # an entry's break may not have followed its entry to this trade yet
                BreakRow.trade_id == trade_id if cause == "trade" else true(),
                BreakRow.rule == row.rule,
                BreakRow.cause == cause,
                BreakRow.cleared_at.is_(None),
                BreakRow.id != row.id,
            )
            other = db.scalars(same).first()
            if other:
                later = max(row, other, key=lambda r: (r.explained_at or _NEVER, r.seq))
                forget = later.retrospective and not later.reason  # these leave no history
                if forget:
                    db.delete(later)
                else:
                    later.cleared_at = now()
                db.flush()
                if forget and later is row:
                    continue
        row.trade_id, row.cause = trade_id, cause
        db.flush()


def follow_entries(db, owner_id):
    """An entry, with its stops, may now be part of another trade than before."""
    rows = db.scalars(owned(BreakRow, owner_id).where(BreakRow.cause != "trade")).all()
    if not rows:
        return
    trade_of = {}
    columns = select(TrancheRow.id, TrancheRow.trade_id).where(TrancheRow.owner_id == owner_id)
    for tranche_id, trade_id in db.execute(columns):
        trade_of[entry_cause(tranche_id)] = trade_id
    columns = (
        select(StopEvent.id, TrancheRow.trade_id)
        .join(TrancheRow, TrancheRow.id == StopEvent.tranche_id)
        .where(StopEvent.owner_id == owner_id)
    )
    for stop_id, trade_id in db.execute(columns):
        trade_of[f"stop:{stop_id}"] = trade_id
    for row in rows:
        # an entry that is in no trade for now keeps the trade it was last part of
        trade_id = trade_of.get(row.cause)
        if trade_id and trade_id != row.trade_id:
            row.trade_id = trade_id
    db.flush()
