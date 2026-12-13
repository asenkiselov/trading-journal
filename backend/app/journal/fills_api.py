"""Fills added by hand and corrections to stored ones (TRD-P0-011, 012)."""

import uuid

from fastapi import APIRouter, HTTPException

from app.journal import schemas, store
from app.journal.deps import Db, Owner, fetch
from app.journal.grouping import group, trade_date
from app.journal.models import FillAdjustment, FillRecord
from app.journal.rebuild import rebuild
from app.journal.views import number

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
            FillRecord.side == body.side,
            FillRecord.quantity == body.quantity,
        )
    )
    day = trade_date(body.executed_at)
    if not body.confirm_duplicate and any(trade_date(r.executed_at) == day for r in synced):
        _refuse("duplicate", "A synced fill looks the same. Save it anyway?")

    after = _split_fills([*before, new])
    changed = [i for i in after if i not in _split_fills(before)]
    if changed and not body.confirm_split:
        parts = [
            {"direction": direction, "quantity": number(quantity)}
            for direction, quantity in after[changed[0]]
        ]
        _refuse("split", "This closes a position and opens the opposite one.", parts=parts)

    db.add(record)
    db.flush()
    rebuild(db, owner.id, *position)
    db.commit()
    return {"id": str(record.id)}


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
    db.commit()
    return {"id": str(adjustment.id)}
