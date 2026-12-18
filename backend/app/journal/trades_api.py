"""Trades, stops and voiding (TRD-P0-005, 006, 010, 013, 015)."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from sqlalchemy import delete

from app.journal import schemas, store, views
from app.journal.deps import Db, Owner, fetch
from app.journal.grouping import group
from app.journal.models import (
    ExitReason,
    FillRecord,
    GroupingChoice,
    MistakeTag,
    Setup,
    StopEvent,
    TradeMistakeTag,
    TradeRow,
    TrancheRow,
)
from app.journal.rebuild import rebuild
from app.models import now
from app.performance import stats
from app.rules.breaks import refresh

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
        "totals": stats.list_totals(closed),
    }


@router.get("/trades/{trade_id}")
def read_trade(trade_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    journal, row = _trade(db, owner.id, trade_id)
    return journal.detail(row)


@router.patch("/trades/{trade_id}")
def change_trade(trade_id: UUID, change: schemas.TradeChange, db: Db, owner: Owner):
    store.lock(db, owner.id)
    journal, row = _trade(db, owner.id, trade_id)
    sent = change.model_fields_set
    reviewing = sent & {"exit_reason_id", "mistake_tag_ids", "lesson", "reviewed"}
    if reviewing and row.voided_at:
        raise HTTPException(409, "The trade is voided.")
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
    if "exit_reason_id" in sent:
        if change.exit_reason_id:
            reason = fetch(db, ExitReason, owner.id, change.exit_reason_id)
            # a disagreement can offer one that has been retired since
            offered = str(reason.id) in conflict.get("exitReasonId", [])
            if reason.retired_at and reason.id != row.exit_reason_id and not offered:
                raise HTTPException(409, "That exit reason is retired.")
        row.exit_reason_id = change.exit_reason_id
        conflict.pop("exitReasonId", None)
    if "mistake_tag_ids" in sent:
        _set_tags(db, owner.id, row, set(change.mistake_tag_ids))
    if "lesson" in sent:
        row.lesson = change.lesson
        conflict.pop("lesson", None)
    if reviewing:
        db.flush()
        _mark_reviewed(db, owner.id, journal, row)
    row.conflict = conflict or None
    db.flush()
    if sent & {"setup_id", "no_plan"}:
        refresh(db, owner.id)
    answer = views.Journal(db, owner.id).detail(row)
    db.commit()
    return answer


def _set_tags(db, owner_id, row, wanted):
    query = store.owned(TradeMistakeTag, owner_id).where(TradeMistakeTag.trade_id == row.id)
    held = {link.tag_id: link for link in db.scalars(query)}
    for tag_id in wanted - set(held):
        if fetch(db, MistakeTag, owner_id, tag_id).retired_at:
            raise HTTPException(409, "That mistake tag is retired.")
        db.add(TradeMistakeTag(owner_id=owner_id, trade_id=row.id, tag_id=tag_id))
    for tag_id in set(held) - wanted:
        db.delete(held[tag_id])


def _mark_reviewed(db, owner_id, journal, row):
    """Remember the executions the review was made on, or forget them if it is empty."""
    query = store.owned(TradeMistakeTag, owner_id).where(TradeMistakeTag.trade_id == row.id)
    empty = not (row.exit_reason_id or row.lesson or db.scalars(query.limit(1)).first())
    row.reviewed_fills = None if empty else journal.fingerprint(journal.grouped(row)[0])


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
    refresh(db, owner.id)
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


def settle_stops(db, owner_id, trade_row, tranche_id):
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
        settle_stops(db, owner.id, trade_row, row.id)
    db.flush()
    db.refresh(event)
    refresh(db, owner.id)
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


# Merge and split entries (TRD-P1-001; D10da-1 to D10da-4). Only a grouping choice per fill is
# stored; the fills never change. The trader only: these routes are not in AGENT_ROUTES.


def _refused(field, kind):
    return RequestValidationError([{"loc": ("body", field), "type": kind}])


def _changeable(db, owner_id, trade_id):
    store.lock(db, owner_id)
    journal, row = _trade(db, owner_id, trade_id)
    if row.voided_at:
        raise HTTPException(409, "The trade is voided.")
    trade, _, _, ids = journal.evaluate(row)
    return row, trade, ids


def _choose(db, owner, fill_ids, key):
    """Each fill joins tranche `key`, or its order again when `key` is None."""
    db.execute(
        delete(GroupingChoice).where(
            GroupingChoice.owner_id == owner.id, GroupingChoice.fill_id.in_(fill_ids)
        )
    )
    if key:
        for fill_id in fill_ids:
            db.add(
                GroupingChoice(
                    owner_id=owner.id, fill_id=fill_id, group_key=key, author=owner.username
                )
            )
    db.flush()


def _regrouped(db, owner, row):
    rebuild(db, owner.id, row.broker, row.account, row.symbol)
    refresh(db, owner.id)
    db.commit()
    db.expire_all()
    journal, row = _trade(db, owner.id, row.id)
    return journal.detail(row)


def _new_key():
    return f"group:{uuid4().hex}"


def _opening(tranche):
    return list(dict.fromkeys(e.fill_id for e in tranche.entries))


@router.post("/trades/{trade_id}/merge")
def merge_entries(trade_id: UUID, body: schemas.Merge, db: Db, owner: Owner):
    """Two or more entries of this trade become one; stops follow the rebuild's rule."""
    row, trade, ids = _changeable(db, owner.id, trade_id)
    wanted = list(dict.fromkeys(body.tranche_ids))
    keys = {row_id: key for key, row_id in ids.items()}
    if len(wanted) < 2:
        raise _refused("trancheIds", "too_short")
    if any(i not in keys for i in wanted):
        raise _refused("trancheIds", "not_in_trade")
    picked = [t for t in trade.tranches if t.key in {keys[i] for i in wanted}]
    _choose(db, owner, [f for t in picked for f in _opening(t)], _new_key())
    return _regrouped(db, owner, row)


@router.post("/tranches/{tranche_id}/split")
def split_entry(tranche_id: UUID, body: schemas.Split, db: Db, owner: Owner):
    """The named opening fills and the rest become two entries. The part with the entry's
    earliest fill stays the entry, with its stops; the other is a new add (D10da-3)."""
    store.lock(db, owner.id)
    tranche_row = fetch(db, TrancheRow, owner.id, tranche_id)
    if not tranche_row.trade_id:
        raise HTTPException(404, "Not found.")
    row, trade, ids = _changeable(db, owner.id, tranche_row.trade_id)
    key = next((k for k, row_id in ids.items() if row_id == tranche_row.id), None)
    if key is None:
        raise HTTPException(409, "The entry has changed; open the trade again.")
    tranche = next(t for t in trade.tranches if t.key == key)
    held = _opening(tranche)
    named = set(body.fill_ids)
    if not named or named == set(held) or not named <= set(held):
        raise _refused("fillIds", "not_a_part_of_the_entry")
    moving = [f for f in held if f in named]
    if held[0] in named:
        moving = [f for f in held if f not in named]
    staying = [f for f in held if f not in moving]
    # "#2" marks a key seen in a second trade; the stored key is the key itself
    base = tranche.key.split("#")[0]
    _choose(db, owner, staying, base if base.startswith("group:") else None)
    _choose(db, owner, moving, _new_key())
    # the entry's row goes where its first fill goes (rebuild): make that the earliest kept fill,
    # so the kept part keeps the row and its stops (D10da-3)
    kept = [str(f) for f in staying]
    tranche_row.fill_ids = kept + [i for i in tranche_row.fill_ids if i not in kept]
    db.flush()
    return _regrouped(db, owner, row)


@router.post("/trades/{trade_id}/grouping/reset")
def reset_grouping(trade_id: UUID, db: Db, owner: Owner):
    """Back to grouping by order (D10da-4)."""
    row, trade, _ = _changeable(db, owner.id, trade_id)
    # its entries' fills only: a fill that closes this trade may open the next, with its own choice
    _choose(db, owner, [f for t in trade.tranches for f in _opening(t)], None)
    return _regrouped(db, owner, row)
