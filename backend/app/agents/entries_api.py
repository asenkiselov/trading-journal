"""Agent entries: agents offer values for blank fields; the user decides (API-P0-010, 012)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import Field, ValidationError
from sqlalchemy import func, select

from app.agents import entries
from app.agents.models import AgentEntry
from app.journal import store
from app.journal.deps import Actor, Db, Owner, fetch
from app.journal.models import TradeRow
from app.journal.schemas import Input
from app.rules.api import SectorChange
from app.rules.bans import ticker_key
from app.rules.breaks import refresh

router = APIRouter(prefix="/api")


class Offer(Input):
    field: str = Field(max_length=20)
    value: dict


class SectorOffer(SectorChange):
    pass


def _agent_only(request):
    if not getattr(request.state, "agent", None):
        raise HTTPException(403, "Agents offer values; you can set the field yourself.")


def _refused(refused):
    body = {"detail": "The field is not blank, so the value was not taken."}
    if refused.pending:
        body = {"detail": "A value for this field is already waiting.", "pending": refused.pending}
    else:
        body["current"] = refused.current
    return JSONResponse(body, 409)


@router.post("/trades/{trade_id}/agent-entries", status_code=201)
def offer_value(trade_id: UUID, body: Offer, request: Request, db: Db, owner: Owner, author: Actor):
    _agent_only(request)
    store.lock(db, owner.id)
    try:
        entry = entries.offer(db, owner.id, author, trade_id, body.field, body.value)
    except entries.Refused as refused:
        return _refused(refused)
    answer = entries.view(entry)
    db.commit()
    return answer


@router.post("/rules/sectors/agent-entries", status_code=201)
def offer_sector(body: SectorOffer, request: Request, db: Db, owner: Owner, author: Actor):
    _agent_only(request)
    if not body.sector:
        raise HTTPException(422, "Send a sector.")
    store.lock(db, owner.id)
    try:
        entry = entries.offer_sector(db, owner.id, author, ticker_key(body.symbol), body.sector)
    except entries.Refused as refused:
        return _refused(refused)
    answer = entries.view(entry)
    db.commit()
    return answer


class Replacement(Input):
    value: dict


def _entry_views(db, owner_id, found):
    ids = {e.trade_id for e in found if e.trade_id}
    query = store.owned(TradeRow, owner_id).where(TradeRow.id.in_(ids))
    rows = {r.id: r for r in db.scalars(query)} if ids else {}
    views = []
    for entry in found:
        row = rows.get(entry.trade_id)
        trade = row and {"id": str(row.id), "symbol": row.symbol, "direction": row.direction}
        views.append(entries.view(entry) | {"trade": trade})
    return views


@router.get("/agent-entries")
def list_entries(
    db: Db,
    owner: Owner,
    state: Literal["pending", "decided"] = "pending",
    trade_id: Annotated[UUID | None, Query(alias="tradeId")] = None,
):
    store.lock(db, owner.id, shared=True)
    query = store.owned(AgentEntry, owner.id)
    if state == "pending":
        query = query.where(AgentEntry.decided_at.is_(None))
    else:
        query = query.where(AgentEntry.decided_at.is_not(None))
    if trade_id:
        query = query.where(AgentEntry.trade_id == trade_id)
    found = db.scalars(query.order_by(AgentEntry.seq.desc()).limit(500)).all()
    pending = entries.pending_query(owner.id)
    if trade_id:
        pending = pending.where(AgentEntry.trade_id == trade_id)
    count = db.scalar(select(func.count()).select_from(pending.subquery()))
    return {"items": _entry_views(db, owner.id, found), "pending": count}


def _waiting(db, owner_id, entry_id):
    entry = fetch(db, AgentEntry, owner_id, entry_id)
    if entry.decided_at is not None:
        raise HTTPException(409, "This value was already decided.")
    return entry


def _settle(db, owner, entry, value, author, decision):
    try:
        entries.write(db, owner.id, entry, value, author)
    except entries.Refused as refused:
        db.rollback()
        # the rollback let the lock go; the field was filled meanwhile, so the value is stale
        store.lock(db, owner.id)
        stale = _waiting(db, owner.id, entry.id)
        entries.decide(db, stale, "stale", owner.username)
        db.commit()
        body = {"detail": "The field is no longer blank, so the value was not used."}
        return JSONResponse(body | {"current": refused.current}, 409)
    entries.decide(db, entry, decision, owner.username)
    refresh(db, owner.id)
    answer = entries.view(entry)
    db.commit()
    return answer


@router.post("/agent-entries/{entry_id}/confirm")
def confirm_entry(entry_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id)
    entry = _waiting(db, owner.id, entry_id)
    return _settle(db, owner, entry, entry.value, entry.author, "confirmed")


@router.post("/agent-entries/{entry_id}/replace")
def replace_entry(entry_id: UUID, body: Replacement, db: Db, owner: Owner):
    store.lock(db, owner.id)
    entry = _waiting(db, owner.id, entry_id)
    value = body.value
    if entry.field == "sector":
        try:
            sector = SectorChange.model_validate({"symbol": entry.symbol, **value}).sector
        except ValidationError:
            raise HTTPException(422, "Send a sector of at most 60 characters.") from None
        if not sector:
            raise HTTPException(422, "Send a sector.")
        value = {"sector": sector}
    return _settle(db, owner, entry, value, owner.username, "replaced")


@router.post("/agent-entries/{entry_id}/reject")
def reject_entry(entry_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id)
    entry = _waiting(db, owner.id, entry_id)
    entries.decide(db, entry, "rejected", owner.username)
    answer = entries.view(entry)
    db.commit()
    return answer
