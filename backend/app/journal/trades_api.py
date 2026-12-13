"""Trades, stops and voiding (TRD-P0-005, 006, 010, 013, 015)."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.journal import schemas, store, views
from app.journal.deps import Db, Owner, fetch
from app.journal.grouping import group
from app.journal.models import FillRecord, Setup, StopEvent, TradeRow, TrancheRow
from app.journal.rebuild import rebuild
from app.models import now

router = APIRouter(prefix="/api")


def _trade(db, owner_id, trade_id):
    """The journal and the trade row; one whose fills no longer count is not found."""
    row = fetch(db, TradeRow, owner_id, trade_id)
    journal = views.Journal(db, owner_id)
    if not journal.visible(row):
        raise HTTPException(404, "Not found.")
    return journal, row


@router.get("/trades")
def list_trades(
    db: Db,
    owner: Owner,
    status: Literal["open", "closed", "needs-review", "voided"] | None = None,
    symbol: Annotated[str | None, Query(max_length=20)] = None,
    direction: Literal["long", "short"] | None = None,
    setup_id: Annotated[UUID | None, Query(alias="setupId")] = None,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
):
    store.lock(db, owner.id, shared=True)
    journal = views.Journal(db, owner.id)
    items, closed = [], []
    for row in journal.rows():
        trade, result, _, _ = journal.evaluate(row)
        item = journal.summary(row, trade, result)
        entered = date.fromisoformat(item["entryDate"])
        if status == "needs-review":
            wanted = item["needsReview"]
        elif status:
            wanted = item["status"] == status
        else:
            wanted = item["status"] != "voided"
        wanted = (
            wanted
            and (not symbol or row.symbol == symbol.upper())
            and (not direction or row.direction == direction)
            and (not setup_id or row.setup_id == setup_id)
            and (not start or entered >= start)
            and (not end or entered <= end)
        )
        if wanted:
            items.append((trade.opened_at, item))
            if item["status"] == "closed":
                closed.append(result)
    items.sort(key=lambda pair: (pair[0], pair[1]["id"]), reverse=True)
    return {
        "items": [item for _, item in items],
        "notScored": [journal.fill_view(f.id) for f in journal.not_scored],
        "totals": views.totals(closed),
    }


@router.get("/trades/{trade_id}")
def read_trade(trade_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    journal, row = _trade(db, owner.id, trade_id)
    return journal.detail(row)


@router.patch("/trades/{trade_id}")
def change_trade(trade_id: UUID, change: schemas.TradeChange, db: Db, owner: Owner):
    store.lock(db, owner.id)
    _, row = _trade(db, owner.id, trade_id)
    sent = change.model_fields_set
    conflict = dict(row.conflict or {})
    if "setup_id" in sent:
        if change.setup_id:
            setup = fetch(db, Setup, owner.id, change.setup_id)
            if setup.retired_at and setup.id != row.setup_id:
                raise HTTPException(409, "That setup is retired.")
        row.setup_id = change.setup_id
        row.setup_author = owner.username if change.setup_id else None
        row.setup_confirmed = bool(change.setup_id)
        conflict.pop("setupId", None)
    if "no_plan" in sent:
        row.no_plan = change.no_plan
    if "notes" in sent:
        row.notes = change.notes
        conflict.pop("notes", None)
    row.conflict = conflict or None
    db.flush()
    answer = views.Journal(db, owner.id).detail(row)
    db.commit()
    return answer


@router.post("/trades/{trade_id}/void")
def void_trade(trade_id: UUID, body: schemas.Void, db: Db, owner: Owner):
    store.lock(db, owner.id)
    _, row = _trade(db, owner.id, trade_id)
    position = store.position_of(row)
    if row.voided_at:
        raise HTTPException(409, "The trade is already voided.")
    trades, _ = group(store.load_fills(db, owner.id, position))
    mine = next(
        t
        for t in trades
        if (t.opening_fill_id, t.opening_part) == (row.opening_fill_id, row.opening_part)
    )
    others = {i for t in trades if t is not mine for i in t.fill_ids}
    if others & set(mine.fill_ids):
        raise HTTPException(409, "One of its fills also belongs to another trade.")
    row.voided_at, row.void_reason = now(), body.reason
    query = store.owned(FillRecord, owner.id).where(FillRecord.id.in_(mine.fill_ids))
    for record in db.scalars(query):
        record.voided_at, record.void_trade_id = row.voided_at, row.id
    db.flush()
    rebuild(db, owner.id, *position)
    answer = views.Journal(db, owner.id).detail(row)
    db.commit()
    return answer


def _tranche(db, owner_id, tranche_id):
    """The tranche with its worked-out figures and stop events, locked for a change."""
    store.lock(db, owner_id)
    row = fetch(db, TrancheRow, owner_id, tranche_id)
    if not row.trade_id:
        raise HTTPException(404, "Not found.")
    journal, trade_row = _trade(db, owner_id, row.trade_id)
    if trade_row.voided_at:
        raise HTTPException(409, "The trade is voided.")
    trade, _, events, ids = journal.evaluate(trade_row)
    key = next(k for k, row_id in ids.items() if row_id == row.id)
    tranche = next(t for t in trade.tranches if t.key == key)
    return trade_row, row, trade, tranche, events[key]


def _check_side(trade, tranche, price):
    cost = sum(e.quantity * e.price for e in tranche.entries)
    at_price = price * tranche.quantity
    if trade.direction == "long" and at_price >= cost:
        raise HTTPException(422, "The stop must be below the entry price.")
    if trade.direction == "short" and at_price <= cost:
        raise HTTPException(422, "The stop must be above the entry price.")


def _settle_stops(db, owner_id, trade_row, tranche_id):
    """Choosing an original stop settles the disagreement about that entry only."""
    query = store.owned(TrancheRow, owner_id).where(TrancheRow.trade_id == trade_row.id)
    others = {str(t.id) for t in db.scalars(query)} - {str(tranche_id)}
    conflict = dict(trade_row.conflict or {})
    left = [found for found in conflict.pop("stops", []) if found["tranche"] in others]
    if left:
        conflict["stops"] = left
    trade_row.conflict = conflict or None


def _add_stop(db, owner, trade_row, row, kind, price, at: datetime, reason=None):
    event = StopEvent(
        owner_id=owner.id,
        tranche_id=row.id,
        kind=kind,
        price=price,
        effective_at=at,
        author=owner.username,
        reason=reason,
    )
    db.add(event)
    if kind != "move":
        _settle_stops(db, owner.id, trade_row, row.id)
    db.flush()
    db.refresh(event)
    answer = views.stop_view(event)
    db.commit()
    return answer


@router.post("/tranches/{tranche_id}/stops", status_code=201)
def set_stop(tranche_id: UUID, body: schemas.NewStop, db: Db, owner: Owner):
    trade_row, row, trade, tranche, events = _tranche(db, owner.id, tranche_id)
    kind = "move"
    if not any(e.kind == "original" for e in events):
        kind = "original"
        _check_side(trade, tranche, body.price)
    return _add_stop(db, owner, trade_row, row, kind, body.price, body.at or now())


@router.post("/tranches/{tranche_id}/stop-corrections", status_code=201)
def correct_stop(tranche_id: UUID, body: schemas.Correction, db: Db, owner: Owner):
    trade_row, row, trade, tranche, events = _tranche(db, owner.id, tranche_id)
    if not any(e.kind == "original" for e in events):
        raise HTTPException(409, "There is no original stop to correct yet.")
    _check_side(trade, tranche, body.price)
    return _add_stop(db, owner, trade_row, row, "correction", body.price, now(), body.reason)
