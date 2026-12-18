"""Fills added by hand and corrections to stored ones (TRD-P0-011, 012)."""

import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.journal import schemas, store, views
from app.journal.deps import Db, Owner, fetch
from app.journal.grouping import group, trade_date
from app.journal.models import (
    FillAdjustment,
    FillRecord,
    GroupingChoice,
    StopEvent,
    TrancheRow,
)
from app.journal.rebuild import rebuild
from app.models import now
from app.rules import carry
from app.rules.breaks import refresh

router = APIRouter(prefix="/api/fills")


def _split_fills(fills):
    """{fill id: its parts as (direction, quantity)} for fills shared between two trades."""
    parts = {}
    for trade in group(fills)[0]:
        quantities = {}
        for tranche in trade.tranches:
            for piece in tranche.entries:
                quantities[piece.fill_id] = quantities.get(piece.fill_id, 0) + piece.quantity
            for match in tranche.matches:
                quantities[match.exit_fill_id] = (
                    quantities.get(match.exit_fill_id, 0) + match.quantity
                )
        for fill_id, quantity in quantities.items():
            parts.setdefault(fill_id, []).append((trade.direction, quantity))
    return {fill_id: found for fill_id, found in parts.items() if len(found) > 1}


def _refuse(code, message, **more):
    raise HTTPException(409, {"code": code, "message": message} | more)


def _holding(db, owner_id, fill_id):
    """The trade now holding a fill; the later one if it is shared between two."""
    journal = views.Journal(db, owner_id)
    holding = [
        row
        for row in journal.rows()
        if not row.voided_at and fill_id in journal.grouped(row)[0].fill_ids
    ]
    newest = max(holding, key=lambda row: journal.grouped(row)[1], default=None)
    return newest and str(newest.id)


@router.post("", status_code=201)
def add_fill(body: schemas.NewFill, db: Db, owner: Owner):
    position = (body.broker, body.account, body.symbol)
    store.lock(db, owner.id)
    record = FillRecord(
        id=uuid.uuid4(),
        owner_id=owner.id,
        execution_ref=f"manual:{uuid.uuid4()}",
        source="manual",
        **body.model_dump(exclude={"confirm_duplicate", "confirm_split"}),
    )
    before = store.load_fills(db, owner.id, position)
    new = store.as_fill(record)

    synced = db.scalars(
        store.in_position(FillRecord, owner.id, position).where(
            FillRecord.source == "synced",
            FillRecord.voided_at.is_(None),
            FillRecord.cancelled_at.is_(None),
            FillRecord.side == body.side,
            FillRecord.quantity == body.quantity,
        )
    )
    day = trade_date(body.executed_at)
    if not body.confirm_duplicate:
        if any(trade_date(r.executed_at) == day for r in synced):
            _refuse("duplicate", "A synced fill looks the same. Save it anyway?")
        # a retry after a lost answer must not record the same execution twice
        typed = store.in_position(FillRecord, owner.id, position).where(
            FillRecord.source == "manual",
            FillRecord.voided_at.is_(None),
            FillRecord.side == body.side,
            FillRecord.quantity == body.quantity,
            FillRecord.price == body.price,
            FillRecord.executed_at == body.executed_at,
        )
        if db.scalars(typed.limit(1)).first():
            _refuse("duplicate", "You have already typed this execution. Save it again?")

    after = _split_fills([*before, new])
    changed = [i for i in after if i not in _split_fills(before)]
    if changed and not body.confirm_split:
        parts = [
            {"direction": direction, "quantity": views.number(quantity)}
            for direction, quantity in after[changed[0]]
        ]
        message = "This closes a position and opens the opposite one."
        if changed[0] != new.id:
            other = next(f for f in before if f.id == changed[0])
            message = (
                f"This changes an earlier entry: the {other.side} of "
                f"{views.number(other.quantity)} on {trade_date(other.executed_at)} would close "
                "one position and open the opposite one."
            )
        _refuse("split", message, parts=parts)

    db.add(record)
    db.flush()
    rebuild(db, owner.id, *position)
    answer = {"id": str(record.id), "tradeId": _holding(db, owner.id, record.id)}
    refresh(db, owner.id)
    db.commit()
    return answer


@router.post("/{fill_id}/adjustments", status_code=201)
def adjust_fill(fill_id: uuid.UUID, body: schemas.Adjustment, db: Db, owner: Owner):
    store.lock(db, owner.id)
    record = fetch(db, FillRecord, owner.id, fill_id)
    position = store.position_of(record)
    if record.voided_at:
        raise HTTPException(409, "The fill belongs to a voided trade.")
    adjustment = FillAdjustment(owner_id=owner.id, fill_id=record.id, **body.model_dump())
    db.add(adjustment)
    db.flush()
    rebuild(db, owner.id, *position)
    refresh(db, owner.id)
    db.commit()
    return {"id": str(adjustment.id)}


def _hand_over_to_synced_copy(db, owner_id, manual):
    """A fill typed in and then synced: its breaks and stops belong to the synced one."""
    records = {r.id: r for r in db.scalars(store.owned(FillRecord, owner_id))}
    fills = store.counted(db, owner_id, records.values())
    found = store.duplicates(records.values(), fills)
    twins = next((copies for m, copies in found if m.id == manual.id), [])
    query = store.in_position(TrancheRow, owner_id, store.position_of(manual))
    tranches = db.scalars(query).all()
    mine = next((t for t in tranches if t.fill_ids == [str(manual.id)]), None)
    ids = {str(r.id) for r in twins}
    holding = [t for t in tranches if ids & set(t.fill_ids)]
    if not mine or len(holding) != 1 or mine is holding[0]:
        return  # rebuilding will say that a stop was left behind
    theirs = holding[0]
    carry.merge_entries(db, owner_id, mine.id, theirs.id, theirs.trade_id)
    events = store.owned(StopEvent, owner_id)
    if db.scalars(events.where(StopEvent.tranche_id == theirs.id).limit(1)).first():
        return  # the synced entry has stops of its own
    for event in db.scalars(events.where(StopEvent.tranche_id == mine.id)):
        event.tranche_id = theirs.id


def _hand_over_choice(db, owner, manual):
    """A voided fill is in no entry, so its merge or split goes with it (D10da-1); a copy the
    broker reported of the same execution takes it over, unless it has a choice of its own."""
    query = select(GroupingChoice).where(
        GroupingChoice.owner_id == owner.id, GroupingChoice.fill_id == manual.id
    )
    choice = db.scalars(query).first()
    if choice is None:
        return
    records = {r.id: r for r in db.scalars(store.owned(FillRecord, owner.id))}
    fills = store.counted(db, owner.id, records.values())
    found = store.duplicates(records.values(), fills)
    twins = next((copies for m, copies in found if m.id == manual.id), [])
    for twin in twins:
        if fills[twin.id].group_key is None:
            db.add(
                GroupingChoice(
                    owner_id=owner.id,
                    fill_id=twin.id,
                    group_key=choice.group_key,
                    author=choice.author,
                )
            )
    db.delete(choice)
    db.flush()


@router.post("/{fill_id}/void")
def void_fill(fill_id: uuid.UUID, body: schemas.Void, db: Db, owner: Owner):
    """For a fill typed by mistake or twice; the broker's fills cannot be voided."""
    store.lock(db, owner.id)
    record = fetch(db, FillRecord, owner.id, fill_id)
    if record.source != "manual":
        raise HTTPException(409, "Only a fill added by hand can be voided.")
    if record.voided_at:
        raise HTTPException(409, "The fill is already voided.")
    _hand_over_to_synced_copy(db, owner.id, record)
    _hand_over_choice(db, owner, record)
    record.voided_at, record.void_reason = now(), body.reason
    db.flush()
    rebuild(db, owner.id, *store.position_of(record))
    refresh(db, owner.id)
    db.commit()
    return {"id": str(record.id)}
