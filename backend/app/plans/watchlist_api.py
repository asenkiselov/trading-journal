"""The watchlist (PLAN-P0-001). Every save keeps what it changed; nothing is deleted."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.journal import store
from app.journal.deps import Actor, Db, Owner, fetch
from app.journal.schemas import Input, Notes, Positive
from app.journal.views import number
from app.models import now
from app.plans.models import WatchlistChange, WatchlistEntry
from app.rules.api import Ticker

router = APIRouter(prefix="/api/watchlist")

Status = Literal["WATCH", "NOT YET", "NO"]
Direction = Literal["long", "short"]
FIELDS = ("symbol", "direction", "status", "pivot", "alert_price", "note", "entry_date")


class NewEntry(Input):
    symbol: Ticker
    direction: Direction
    status: Status
    pivot: Positive | None = None
    alert_price: Positive | None = None
    note: Notes = ""
    entry_date: date


class EntryChange(Input):
    symbol: Ticker | None = None
    direction: Direction | None = None
    status: Status | None = None
    pivot: Positive | None = None
    alert_price: Positive | None = None
    note: Notes | None = None
    entry_date: date | None = None


def _values(row):
    """The fields as they are sent, which is also how the history keeps them."""
    return {
        "symbol": row.symbol,
        "direction": row.direction,
        "status": row.status,
        "pivot": number(row.pivot),
        "alertPrice": number(row.alert_price),
        "note": row.note,
        "entryDate": row.entry_date.isoformat(),
    }


def view(row):
    return {"id": str(row.id), **_values(row), "updatedAt": row.updated_at.isoformat()}


def _remember(db, owner, row, old, author):
    new = _values(row)
    if new == old:
        return
    db.add(WatchlistChange(owner_id=owner.id, entry_id=row.id, old=old, new=new, author=author))


def _only_by(db, owner_id, entry_id, author):
    """Every change so far was this agent's: once anyone else touches it, it is not theirs."""
    query = store.owned(WatchlistChange, owner_id).where(WatchlistChange.entry_id == entry_id)
    return all(c.author == author for c in db.scalars(query))


@router.get("")
def list_entries(db: Db, owner: Owner, status: Status | None = None):
    store.lock(db, owner.id, shared=True)
    query = store.owned(WatchlistEntry, owner.id)
    if status:
        query = query.where(WatchlistEntry.status == status)
    return [view(row) for row in db.scalars(query.order_by(WatchlistEntry.seq.desc()))]


@router.post("", status_code=201)
def add_entry(sent: NewEntry, db: Db, owner: Owner, author: Actor):
    store.lock(db, owner.id)
    row = WatchlistEntry(owner_id=owner.id, **sent.model_dump())
    db.add(row)
    db.flush()
    db.refresh(row)
    _remember(db, owner, row, None, author)
    db.commit()
    return view(row)


@router.patch("/{entry_id}")
def change_entry(entry_id: UUID, sent: EntryChange, db: Db, owner: Owner, author: Actor):
    store.lock(db, owner.id)
    row = fetch(db, WatchlistEntry, owner.id, entry_id)
    if author.startswith("agent:") and not _only_by(db, owner.id, row.id, author):
        raise HTTPException(403, "Agents can change only entries no one else has changed.")
    old = _values(row)
    for name, value in sent.model_dump(exclude_unset=True).items():
        # a price can be cleared; the other fields cannot
        if value is not None or name in ("pivot", "alert_price"):
            setattr(row, name, value)
    _remember(db, owner, row, old, author)
    if _values(row) != old:
        row.updated_at = now()
    db.commit()
    return view(row)


@router.get("/{entry_id}/history")
def entry_history(entry_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    fetch(db, WatchlistEntry, owner.id, entry_id)
    query = (
        store.owned(WatchlistChange, owner.id)
        .where(WatchlistChange.entry_id == entry_id)
        .order_by(WatchlistChange.seq.desc())
    )
    return [
        {
            "old": change.old,
            "new": change.new,
            "author": change.author,
            "at": change.created_at.isoformat(),
        }
        for change in db.scalars(query)
    ]
