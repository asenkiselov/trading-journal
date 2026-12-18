"""Reads journal records. Every query is limited to one owner (D-030)."""

from dataclasses import replace

from sqlalchemy import func, select

from app.journal.grouping import Fill, trade_date
from app.journal.models import FillAdjustment, FillRecord, GroupingChoice, StopEvent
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


def choices_by_fill(db, owner_id):
    """{fill id: group key} of the trader's merges and splits (D10da-1)."""
    query = select(GroupingChoice.fill_id, GroupingChoice.group_key).where(
        GroupingChoice.owner_id == owner_id
    )
    return dict(db.execute(query).all())


def counted(db, owner_id, records, with_choices=True, adjustments=None):
    """{fill id: the fill as it counts}: adjustments and grouping choices applied. Every
    grouping reads its fills through here, so the list, a trade and the statistics agree.
    Without choices only the split of a trade into entries differs, never a trade or its money
    (see test_property_choices_move_fills_between_tranches_only)."""
    if adjustments is None:
        adjustments = adjustments_by_fill(db, owner_id)
    choices = choices_by_fill(db, owner_id) if with_choices else {}
    return {r.id: as_fill(r, adjustments.get(r.id, ()), choices.get(r.id)) for r in records}


def as_fill(record, adjustments=(), group_key=None):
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
    voided = record.voided_at is not None or record.cancelled_at is not None
    return replace(fill, voided=voided, group_key=group_key)


def load_fills(db, owner_id, position=None):
    query = in_position(FillRecord, owner_id, position) if position else owned(FillRecord, owner_id)
    return list(counted(db, owner_id, db.scalars(query)).values())


def stop_history(db, owner_id):
    """{tranche row id: events, oldest first}"""
    found = {}
    query = owned(StopEvent, owner_id).order_by(StopEvent.seq)
    for row in db.scalars(query):
        found.setdefault(row.tranche_id, []).append(row)
    return found


def as_stop(event):
    return Stop(event.kind, event.price, event.effective_at, event.confirmed, event.estimated)


def duplicates(records, fills):
    """[(manual record, synced records)] that look like one execution entered twice.

    The broker may report in several parts what was typed as one. `fills` maps a record's
    id to the fill as it counts, adjustments included.
    """

    def day_of(record):
        fill = fills[record.id]
        return (*position_of(record), fill.side, trade_date(fill.executed_at))

    live = [r for r in records if not fills[r.id].voided]
    live.sort(key=lambda r: (fills[r.id].executed_at, r.execution_ref))
    synced = {}
    for record in live:
        if record.source == "synced":
            synced.setdefault(day_of(record), []).append(record)
    pairs = []
    for record in live:
        if record.source != "manual":
            continue
        candidates = synced.get(day_of(record), [])
        orders = {}
        for other in candidates:
            orders.setdefault(other.order_ref, []).append(other)
        # one execution of that size, else one order, else everything that day
        groups = [[c] for c in candidates] + list(orders.values()) + [candidates]
        wanted = fills[record.id].quantity
        for group in groups:
            if group and sum(fills[c.id].quantity for c in group) == wanted:
                pairs.append((record, list(group)))
                synced[day_of(record)] = [c for c in candidates if c not in group]
                break
    return pairs
