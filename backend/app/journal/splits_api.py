"""The stock split helper (SYNC-P1-003; D10db-4): preview, then confirm. The trader only."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import Field, field_validator

from app.journal import schemas, splits, store, views
from app.journal.deps import Db, Owner
from app.journal.models import FillAdjustment, StopEvent, TrancheRow
from app.journal.rebuild import rebuild
from app.rules.breaks import refresh
from app.sync.run import today

router = APIRouter(prefix="/api/splits")


class StockSplit(schemas.Input):
    broker: schemas.Broker
    account: schemas.Account
    symbol: schemas.Symbol
    day: date
    new_shares: int = Field(ge=1, le=1000)
    old_shares: int = Field(ge=1, le=1000)

    @field_validator("day")
    @classmethod
    def _sensible(cls, value):
        if not date(2000, 1, 1) <= value <= today():
            raise ValueError("the date is out of range")
        return value


class ConfirmSplit(StockSplit):
    # what the preview listed: confirming adjusts exactly these, or nothing
    fill_ids: list[UUID] = Field(min_length=1, max_length=500)


def _found(db, owner_id, body):
    if body.new_shares == body.old_shares:
        # named by its field, so the screen can say which value to change
        raise RequestValidationError([{"loc": ("body", "newShares"), "type": "same_as_old"}])
    journal = views.Journal(db, owner_id)
    changes, refused = splits.affected(
        journal.trades,
        journal.records,
        set(journal.adjustments),
        (body.broker, body.account, body.symbol),
        body.day,
        body.new_shares,
        body.old_shares,
    )
    # only trades that are adjusted: a refused one stays in the old prices, stops and all
    touched = {str(c.fill_id) for c in changes}
    # the entries of those trades as they stand, not rows a rebuild retired
    live = store.owned(TrancheRow, owner_id).where(TrancheRow.trade_id.is_not(None))
    tranches = [row for row in db.scalars(live) if touched & set(row.fill_ids)]
    start = splits.start_of(body.day)
    stops = [
        s
        for s in db.scalars(
            store.owned(StopEvent, owner_id)
            .where(StopEvent.tranche_id.in_([t.id for t in tranches]))
            .order_by(StopEvent.effective_at, StopEvent.seq)
        )
        # an original stop (or its correction) is in the old prices whenever it was typed
        if s.kind != "move" or s.effective_at < start
    ]
    return journal, changes, refused, stops


def _view(body, changes, refused, stops):
    pair = lambda before, after: {"before": views.number(before), "after": views.number(after)}  # noqa: E731
    return {
        "reason": splits.reason(body.new_shares, body.old_shares, body.day),
        "fills": [
            {
                "fillId": str(c.fill_id),
                "quantity": pair(*c.quantity),
                "price": pair(*c.price),
            }
            for c in changes
        ],
        "refused": [{"fillId": str(i), "why": why} for i, why in refused],
        # listed, never changed: the trader moves or corrects them
        "stops": [
            {
                "id": str(s.id),
                "trancheId": str(s.tranche_id),
                "kind": s.kind,
                "price": views.number(s.price),
                "effectiveAt": s.effective_at.isoformat(),
                # typed after the split day: it may already be in the new prices
                "typedAfter": s.created_at >= splits.start_of(body.day),
            }
            for s in stops
        ],
    }


@router.post("/preview")
def preview_split(body: StockSplit, db: Db, owner: Owner):
    """What a split would adjust. Creates nothing."""
    store.lock(db, owner.id, shared=True)
    _, changes, refused, stops = _found(db, owner.id, body)
    return _view(body, changes, refused, stops)


@router.post("", status_code=201)
def make_split(body: ConfirmSplit, db: Db, owner: Owner):
    """One adjustment per fill the preview lists; the fills themselves never change."""
    store.lock(db, owner.id)
    journal, changes, refused, stops = _found(db, owner.id, body)
    if not changes:
        raise HTTPException(409, "No execution needs adjusting for this split.")
    if {c.fill_id for c in changes} != set(body.fill_ids):
        raise HTTPException(409, "The executions changed since the preview; preview again.")
    why = splits.reason(body.new_shares, body.old_shares, body.day)
    positions = set()
    for change in changes:
        record = journal.records[change.fill_id]
        db.add(
            FillAdjustment(
                owner_id=owner.id,
                fill_id=record.id,
                quantity=change.quantity[1],
                price=change.price[1],
                reason=why,
            )
        )
        positions.add(store.position_of(record))
    db.flush()
    for position in sorted(positions):
        rebuild(db, owner.id, *position)
    refresh(db, owner.id)
    db.commit()
    return _view(body, changes, refused, stops)
