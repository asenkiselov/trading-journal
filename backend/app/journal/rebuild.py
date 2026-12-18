"""Works the trades of one position out again, keeping what the user added.

Trades and entries are recognised by the fills they hold, never by their order in
time or by order numbers. The caller commits; a failure leaves everything as it was.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select, update

from app.journal.grouping import group
from app.journal.models import (
    Attachment,
    StopEvent,
    TradeMistakeTag,
    TradeRow,
    TrancheRow,
)
from app.journal.results import effective_original
from app.journal.store import as_stop, in_position, load_fills, lock, owned
from app.rules import carry
from app.rules.models import BreakRow, MergedStop


def rebuild(db, owner_id, broker, account, symbol):
    position = (broker, account, symbol)
    lock(db, owner_id)
    fills = load_fills(db, owner_id, position)
    trades, _ = group(fills)
    opened = {f.id: (f.executed_at, f.execution_ref) for f in fills}

    query = in_position(TradeRow, owner_id, position).where(TradeRow.voided_at.is_(None))
    # a trade's first fill may have left this position, such as after a ticker change
    last = (datetime.max.replace(tzinfo=UTC), "")
    old = sorted(
        db.scalars(query),
        key=lambda r: (opened.get(r.opening_fill_id, last), r.opening_part, str(r.id)),
    )
    live = {row.id for row in old}
    tranche_rows = [
        t
        for t in db.scalars(in_position(TrancheRow, owner_id, position))
        if t.trade_id is None or t.trade_id in live
    ]
    held = {row.id: set() for row in old}
    for tranche in tranche_rows:
        if tranche.trade_id:
            held[tranche.trade_id].update(tranche.fill_ids)

    entered = [{str(e.fill_id) for t in trade.tranches for e in t.entries} for trade in trades]
    every = [{str(i) for i in trade.fill_ids} for trade in trades]
    rows, merged = _match_trades(old, held, trades, entered, every)

    for index, trade in enumerate(trades):
        row = rows[index]
        if row is None:
            row = rows[index] = TradeRow(
                owner_id=owner_id,
                broker=broker,
                account=account,
                symbol=symbol,
                anchor_fill_id=trade.opening_fill_id,
            )
            db.add(row)
        row.direction = trade.direction
        row.opening_fill_id, row.opening_part = trade.opening_fill_id, trade.opening_part
    db.flush()

    for index, row in merged:
        if index is not None:
            _carry(row, rows[index])
            _move_tags_and_screenshots(db, owner_id, row, rows[index])
            carry.merge_trades(db, owner_id, row.id, rows[index].id)
            # imported here: the plans package builds on the journal
            from app.plans import link

            link.merge_trades(db, owner_id, row, rows[index])
            from app.agents import entries

            entries.merge_trades(db, owner_id, row, rows[index])
    parked = {row.id for index, row in merged if index is None and _added_to(db, owner_id, row)}
    tranche_rows = [t for t in tranche_rows if t.trade_id not in parked]
    _place_tranches(db, owner_id, position, trades, rows, tranche_rows)
    carry.follow_entries(db, owner_id)
    from app.plans import link

    for _, row in merged:
        if row.id not in parked:
            link.forget_trade(db, owner_id, row)
            from app.agents import entries

            entries.forget_trade(db, owner_id, row)
            db.delete(row)
    db.flush()


def _added_to(db, owner_id, row):
    """Has the user put anything on this trade that must not be lost?"""
    if row.setup_id or row.notes or row.no_plan or row.conflict:
        return True
    if row.exit_reason_id or row.lesson:
        return True
    if carry.has_reason(db, owner_id, BreakRow.trade_id == row.id):
        return True
    # imported here: the plans package builds on the journal
    from app.plans.models import Plan, PlanRefusal

    chosen = owned(Plan, owner_id).where(Plan.trade_id == row.id, Plan.link_kind == "user")
    if db.scalars(chosen.limit(1)).first() or db.get(PlanRefusal, row.id):
        return True
    for model in (TradeMistakeTag, Attachment):
        held = select(model.trade_id).where(model.owner_id == owner_id, model.trade_id == row.id)
        if db.scalars(held.limit(1)).first():
            return True
    query = (
        owned(StopEvent, owner_id)
        .join(TrancheRow, TrancheRow.id == StopEvent.tranche_id)
        .where(TrancheRow.trade_id == row.id)
    )
    return db.scalars(query.limit(1)).first() is not None


def _match_trades(old, held, trades, entered, every):
    """Give each old trade a new one of the same direction, by its first fill, then overlap."""
    candidates = []
    for order, row in enumerate(old):
        for index, trade in enumerate(trades):
            shared = len(held[row.id] & entered[index])
            if trade.direction == row.direction and shared:
                elsewhere = str(row.anchor_fill_id) not in entered[index]
                candidates.append((elsewhere, -shared, order, index))
    rows, taken = [None] * len(trades), set()
    for _, _, order, index in sorted(candidates):
        if rows[index] is None and order not in taken:
            rows[index] = old[order]
            taken.add(order)
    merged = []
    for order, row in enumerate(old):
        if order in taken:
            continue
        sharing = [c for c in candidates if c[2] == order]
        if sharing:
            index = min(sharing)[3]
        else:
            # no trade in this direction holds its entries any more
            holding = [i for i, fill_ids in enumerate(every) if held[row.id] & fill_ids]
            index = holding[0] if holding else None
        merged.append((index, row))
    return rows, merged


def _disagreement(tranche_id, prices):
    """`tranche_id` is empty when the stops belong to an entry that is gone."""
    return {
        "tranche": str(tranche_id) if tranche_id else None,
        "prices": sorted(f"{p.normalize():f}" for p in prices),
    }


def _record(trade_row, key, *values):
    """Add to the list of things that disagree, without losing or repeating any."""
    conflict = dict(trade_row.conflict or {})
    found = list(conflict.get(key, []))
    found += [v for v in values if v not in found]
    conflict[key] = found
    trade_row.conflict = conflict


def _carry(old, new):
    """Move the user's entries to the trade that took over; record what disagrees."""
    for key, values in (old.conflict or {}).items():
        _record(new, key, *values)
    same_direction = old.direction == new.direction
    if old.setup_id:
        if same_direction and not new.setup_id:
            new.setup_id, new.setup_author = old.setup_id, old.setup_author
            new.setup_confirmed = old.setup_confirmed
        elif old.setup_id != new.setup_id:
            current = [str(new.setup_id)] if new.setup_id else []
            _record(new, "setupId", *current, str(old.setup_id))
    if same_direction:
        new.no_plan = bool(new.no_plan or old.no_plan)
    for name, key in (("notes", "notes"), ("lesson", "lesson"), ("exit_reason_id", "exitReasonId")):
        ours, theirs = getattr(new, name), getattr(old, name)
        if not theirs:
            continue
        if same_direction and not ours:
            setattr(new, name, theirs)
        elif theirs != ours:
            _record(new, key, *[str(v) for v in (ours, theirs) if v])
    new.reviewed_fills = new.reviewed_fills or old.reviewed_fills


def _move_tags_and_screenshots(db, owner_id, old, new):
    """Facts about the trade rather than choices between two, so nothing can disagree."""
    query = owned(TradeMistakeTag, owner_id).where(TradeMistakeTag.trade_id.in_([old.id, new.id]))
    links = db.scalars(query).all()
    held = {link.tag_id for link in links if link.trade_id == new.id}
    for link in links:
        if link.trade_id == old.id:
            if link.tag_id not in held:
                db.add(TradeMistakeTag(owner_id=owner_id, trade_id=new.id, tag_id=link.tag_id))
            db.delete(link)
    db.execute(
        update(Attachment)
        .where(Attachment.owner_id == owner_id, Attachment.trade_id == old.id)
        .values(trade_id=new.id)
    )


def _place_tranches(db, owner_id, position, trades, rows, existing):
    broker, account, symbol = position
    wanted = [
        (trade_row, number, [str(e.fill_id) for e in tranche.entries])
        for trade, trade_row in zip(trades, rows, strict=True)
        for number, tranche in enumerate(trade.tranches)
    ]
    # a row's first fill is the one it was made for, so it goes where that fill goes; between
    # rows that share as many fills, the one made for the earlier fill stays (D10da-3)
    candidates = sorted(
        (
            row.fill_ids[0] not in fill_ids,
            -len(set(row.fill_ids) & set(fill_ids)),
            fill_ids.index(row.fill_ids[0]) if row.fill_ids[0] in fill_ids else 0,
            index,
            str(row.id),
            row,
        )
        for index, (_, _, fill_ids) in enumerate(wanted)
        for row in existing
        if set(row.fill_ids) & set(fill_ids)
    )
    placed, used = {}, set()
    for _, _, _, index, row_id, row in candidates:
        if index not in placed and row_id not in used:
            placed[index] = row
            used.add(row_id)

    for index, (trade_row, number, fill_ids) in enumerate(wanted):
        row = placed.get(index)
        if row is None:
            row = placed[index] = TrancheRow(
                owner_id=owner_id, broker=broker, account=account, symbol=symbol
            )
            db.add(row)
        known = [i for i in (row.fill_ids or []) if i in fill_ids]
        row.trade_id, row.position = trade_row.id, number
        row.fill_ids = known + [i for i in fill_ids if i not in known]
    db.flush()

    for row in existing:
        if str(row.id) not in used:
            _retire(db, owner_id, row, wanted, placed, trades, rows)
    db.flush()


def _remember_origin(db, owner_id, row, target, stops, first):
    """Stops of two entries in one list: a later check must not read them as one history.

    `first`: the entry had no stops yet, so these simply become its own.
    """
    if first:
        db.execute(
            update(MergedStop)
            .where(MergedStop.owner_id == owner_id, MergedStop.into_tranche == row.id)
            .values(into_tranche=target.id)
        )
        return
    query = owned(MergedStop, owner_id).where(MergedStop.stop_id.in_([s.id for s in stops]))
    known = {m.stop_id for m in db.scalars(query)}
    # compared with when stops were entered, so it must come from the same clock: the database's
    at = db.scalar(select(func.clock_timestamp()))
    merge = {"from_tranche": row.id, "into_tranche": target.id, "merged_at": at}
    for stop in stops:
        if stop.id not in known:
            db.add(MergedStop(owner_id=owner_id, stop_id=stop.id, **merge))


def _retire(db, owner_id, row, wanted, placed, trades, rows):
    """An entry with no counterpart: what the user added moves to the entry that absorbed it,
    or waits.
    """

    def history(tranche_id):
        query = owned(StopEvent, owner_id).where(StopEvent.tranche_id == tranche_id)
        return db.scalars(query.order_by(StopEvent.seq)).all()

    stops = history(row.id)
    absorbed = [i for i, (_, _, fill_ids) in enumerate(wanted) if set(row.fill_ids) & set(fill_ids)]
    if absorbed:
        target, trade_row = placed[absorbed[0]], wanted[absorbed[0]][0]
        theirs = history(target.id)
        _remember_origin(db, owner_id, row, target, stops, first=not theirs)
        chosen = [effective_original([as_stop(s) for s in h]) for h in (stops, theirs)]
        prices = {stop.price for stop in chosen if stop}
        if len(prices) > 1:
            _record(trade_row, "stops", _disagreement(target.id, prices))
        db.execute(
            update(StopEvent)
            .where(StopEvent.owner_id == owner_id, StopEvent.tranche_id == row.id)
            .values(tranche_id=target.id)
        )
        carry.merge_entries(db, owner_id, row.id, target.id, trade_row.id)
        db.delete(row)
    elif not stops and not carry.has_reason(
        db, owner_id, BreakRow.cause == carry.entry_cause(row.id)
    ):
        db.delete(row)
    elif row.trade_id:
        # its fills only close something now; keep the stops in case it comes back
        holding = [
            trade_row
            for trade, trade_row in zip(trades, rows, strict=True)
            if set(row.fill_ids) & {str(i) for i in trade.fill_ids}
        ] or [r for r in rows if r.id == row.trade_id]  # else the trade it was part of
        if holding and stops:
            _record(holding[0], "stops", _disagreement(None, {s.price for s in stops}))
        row.trade_id = None
