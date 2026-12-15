"""Agent entries (API-P0-010, 012; D8ba-4, D8ba-5).

An agent offers a value for a blank field. It is kept here, beside the record, until the user
confirms, replaces or rejects it, so a value nobody confirmed never counts anywhere.
"""

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field, StringConstraints, ValidationError, model_validator
from sqlalchemy import func, select

from app.agents.models import AgentEntry
from app.journal import store
from app.journal.deps import fetch
from app.journal.models import (
    ExitReason,
    MistakeTag,
    Setup,
    StopEvent,
    TradeMistakeTag,
    TradeRow,
)
from app.journal.schemas import Input, Notes, Positive
from app.journal.views import number
from app.rules import evaluate
from app.rules.models import TickerSector

SetupText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Text = Annotated[Notes, StringConstraints(min_length=1)]


class SetupValue(Input):
    setup_id: UUID | None = None
    # a setup the agent names that is not in the list: the user maps it by replacing
    text: SetupText | None = None

    @model_validator(mode="after")
    def one(self):
        if not (self.setup_id or self.text):
            raise ValueError("send a setupId or a text")
        return self


class StopValue(Input):
    # the first entry's original stop; stops of adds are left to the user
    price: Positive


class ExitReasonValue(Input):
    exit_reason_id: UUID


class TagsValue(Input):
    ids: Annotated[list[UUID], Field(min_length=1, max_length=20)]


class TextValue(Input):
    text: Text


TRADE_FIELDS = {
    "setup": SetupValue,
    "stop": StopValue,
    "exitReason": ExitReasonValue,
    "mistakeTags": TagsValue,
    "lesson": TextValue,
    "notes": TextValue,
}


class Refused(Exception):
    """A field that is not blank: the agent is told what is there (spec 7 errors)."""

    def __init__(self, current=None, pending=None):
        self.current, self.pending = current, pending


def parse(field, value):
    """The checked value, in the form it is stored (camel-case names, text numbers)."""
    model = TRADE_FIELDS.get(field)
    if model is None:
        raise HTTPException(422, f"Unknown field: {field}.")
    try:
        parsed = model.model_validate(value)
    except ValidationError as error:
        problems = [{"loc": e["loc"], "type": e["type"]} for e in error.errors()]
        raise HTTPException(422, problems) from None
    return parsed, parsed.model_dump(mode="json", by_alias=True, exclude_none=True)


def view(entry):
    return {
        "id": str(entry.id),
        "tradeId": entry.trade_id and str(entry.trade_id),
        "symbol": entry.symbol,
        "field": entry.field,
        "value": entry.value,
        "author": entry.author,
        "createdAt": entry.created_at.isoformat(),
        "state": entry.decision or "pending",
        "decidedAt": entry.decided_at and entry.decided_at.isoformat(),
        "decidedBy": entry.decided_by,
    }


def pending_query(owner_id):
    return store.owned(AgentEntry, owner_id).where(AgentEntry.decided_at.is_(None))


class Trade:
    """A trade as the blank tests and the confirmations need it."""

    def __init__(self, db, owner_id, trade_id):
        self.db, self.owner_id = db, owner_id
        self.row = fetch(db, TradeRow, owner_id, trade_id)
        if self.row.voided_at:
            raise HTTPException(409, "The trade is voided.")
        self.facts, _ = evaluate.load(db, owner_id)
        self.mine = next((m for m in self.facts.trades if m.id == self.row.id), None)
        if self.mine is None:
            raise HTTPException(409, "The trade is not counted now. Try again after a sync.")

    def first_entry(self):
        return self.mine.trade.tranches[0]

    def current(self, field, parsed):
        """What the field holds now, or None when it is blank."""
        row = self.row
        if field == "setup":
            return row.setup_id and str(row.setup_id)
        if field == "stop":
            tranche = self.first_entry()
            found = [s for s in self.mine.stops.get(tranche.key, []) if s.kind == "original"]
            return number(found[-1].price) if found else None
        if field == "exitReason":
            return row.exit_reason_id and str(row.exit_reason_id)
        if field == "mistakeTags":
            query = store.owned(TradeMistakeTag, self.owner_id).where(
                TradeMistakeTag.trade_id == row.id
            )
            held = sorted(str(link.tag_id) for link in self.db.scalars(query))
            return held or None
        return getattr(row, field) or None  # lesson, notes

    def check(self, field, parsed):
        """The value is usable: things it names exist, are active, and a stop is on its side."""
        db, owner_id = self.db, self.owner_id
        if field == "setup" and parsed.setup_id:
            if fetch(db, Setup, owner_id, parsed.setup_id).retired_at:
                raise HTTPException(409, "That setup is retired.")
        if field == "exitReason":
            if fetch(db, ExitReason, owner_id, parsed.exit_reason_id).retired_at:
                raise HTTPException(409, "That exit reason is retired.")
        if field == "mistakeTags":
            for tag_id in parsed.ids:
                if fetch(db, MistakeTag, owner_id, tag_id).retired_at:
                    raise HTTPException(409, "That mistake tag is retired.")
        if field == "stop":
            # imported here: the trade routes build on the journal, as this does
            from app.journal.trades_api import _check_side

            _check_side(self.mine.trade, self.first_entry(), parsed.price)


def offer(db, owner_id, author, trade_id, field, value):
    parsed, stored = parse(field, value)
    trade = Trade(db, owner_id, trade_id)
    trade.check(field, parsed)
    current = trade.current(field, parsed)
    if current is not None:
        raise Refused(current=current)
    waiting = db.scalars(
        pending_query(owner_id).where(
            AgentEntry.trade_id == trade.row.id, AgentEntry.field == field
        )
    ).first()
    if waiting:
        raise Refused(pending=view(waiting))
    entry = AgentEntry(
        owner_id=owner_id, trade_id=trade.row.id, field=field, value=stored, author=author
    )
    db.add(entry)
    db.flush()
    db.refresh(entry)
    return entry


def offer_sector(db, owner_id, author, key, sector):
    held = db.scalars(store.owned(TickerSector, owner_id).where(TickerSector.symbol == key)).first()
    if held:
        raise Refused(current=held.sector)
    waiting = db.scalars(
        pending_query(owner_id).where(AgentEntry.symbol == key, AgentEntry.field == "sector")
    ).first()
    if waiting:
        raise Refused(pending=view(waiting))
    entry = AgentEntry(
        owner_id=owner_id, symbol=key, field="sector", value={"sector": sector}, author=author
    )
    db.add(entry)
    db.flush()
    db.refresh(entry)
    return entry


def write(db, owner_id, entry, value, author):
    """Put a value into the record through the same rules as the user's own edits.

    `author` is the agent for a confirmation and the user for a replacement. Raises Refused
    when the field is no longer blank.
    """
    if entry.field == "sector":
        held = db.scalars(
            store.owned(TickerSector, owner_id).where(TickerSector.symbol == entry.symbol)
        ).first()
        if held:
            raise Refused(current=held.sector)
        db.add(TickerSector(owner_id=owner_id, symbol=entry.symbol, sector=value["sector"]))
        return
    parsed, _ = parse(entry.field, value)
    if entry.trade_id is None:
        raise Refused()
    trade = Trade(db, owner_id, entry.trade_id)
    current = trade.current(entry.field, parsed)
    if current is not None:
        raise Refused(current=current)
    if entry.field == "setup" and not parsed.setup_id:
        raise HTTPException(409, "Choose a setup from the list: replace the value with one.")
    trade.check(entry.field, parsed)
    row = trade.row
    conflict = dict(row.conflict or {})
    if entry.field == "setup":
        row.setup_id, row.setup_author, row.setup_confirmed = parsed.setup_id, author, True
        conflict.pop("setupId", None)
    elif entry.field == "stop":
        from app.journal.trades_api import settle_stops

        tranche = trade.first_entry()
        tranche_id = trade.mine.rows.get(tranche.key)
        if tranche_id is None:
            raise HTTPException(409, "The entry is not stored yet. Try again.")
        db.add(
            StopEvent(
                owner_id=owner_id,
                tranche_id=tranche_id,
                kind="original",
                price=Decimal(parsed.price),
                effective_at=trade.facts.moments(tranche)[0].at,
                author=author,
                reason=None if author == entry.author else "replaced an agent's value",
            )
        )
        settle_stops(db, owner_id, row, tranche_id)
    else:
        from app.journal import views
        from app.journal.trades_api import _mark_reviewed, _set_tags

        if entry.field == "exitReason":
            row.exit_reason_id = parsed.exit_reason_id
            conflict.pop("exitReasonId", None)
        elif entry.field == "mistakeTags":
            _set_tags(db, owner_id, row, set(parsed.ids))
        else:
            setattr(row, entry.field, parsed.text)
            conflict.pop(entry.field, None)
        if entry.field != "notes":
            db.flush()
            _mark_reviewed(db, owner_id, views.Journal(db, owner_id), row)
    row.conflict = conflict or None


def decide(db, entry, decision, by):
    entry.decision, entry.decided_by = decision, by
    entry.decided_at = func.clock_timestamp()
    db.flush()
    db.refresh(entry)


def merge_trades(db, owner_id, old_row, new_row):
    """A rebuild joins `old_row` into `new_row`: waiting values follow, unless one for the same
    field already waits on the joined trade."""
    query = pending_query(owner_id).where(AgentEntry.trade_id.in_([old_row.id, new_row.id]))
    found = db.scalars(query.order_by(AgentEntry.seq)).all()
    kept = {e.field for e in found if e.trade_id == new_row.id}
    for entry in found:
        if entry.trade_id == old_row.id:
            if entry.field in kept:
                decide(db, entry, "stale", "app")
            else:
                entry.trade_id = new_row.id
                kept.add(entry.field)
    db.flush()


def forget_trade(db, owner_id, row):
    """A trade row that a rebuild removes: what waited for it can no longer be used."""
    query = pending_query(owner_id).where(AgentEntry.trade_id == row.id)
    for entry in db.scalars(query):
        decide(db, entry, "stale", "app")


def count_pending(db, owner_id):
    return db.scalar(select(func.count()).select_from(pending_query(owner_id).subquery()))
