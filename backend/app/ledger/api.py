"""The account: cash items, balances and the check against the broker."""

from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from pydantic import AfterValidator, StringConstraints, model_validator

from app.journal import store
from app.journal.deps import Db, Owner, fetch
from app.journal.grouping import SCORED_TYPES, trade_date
from app.journal.schemas import Account, Broker, Input, Notes, Number
from app.journal.views import money, number
from app.ledger import explain, figures, history, items, returns
from app.ledger.balance import ZERO, usd_of
from app.ledger.models import CashMatch, ManualCash
from app.models import now
from app.sync.connector import CURRENCIES
from app.sync.models import SyncRun
from app.sync.run import today

router = APIRouter(prefix="/api/account")


def _past(value):
    if not date(1990, 1, 1) <= value <= today():
        raise ValueError("the date is out of range")
    return value


class CashBody(Input):
    broker: Broker
    account: Account
    kind: Literal["deposit", "withdrawal", "dividend", "tax", "interest", "fx", "fee", "other"]
    day: Annotated[date, AfterValidator(_past)]
    amount: Number
    currency: Literal[CURRENCIES] = "USD"
    note: Annotated[Notes, StringConstraints(strip_whitespace=True, max_length=500)] = ""

    @model_validator(mode="after")
    def _signed(self):
        if not self.amount:
            raise ValueError("the amount is zero")
        # money in or out is what the type says, whichever sign was typed
        if self.kind == "deposit":
            self.amount = abs(self.amount)
        elif self.kind == "withdrawal":
            self.amount = -abs(self.amount)
        return self


class Match(Input):
    reference: Annotated[str, StringConstraints(min_length=1, max_length=90)]
    same: bool


def _item(item, rates):
    legs = usd_of(item, rates)
    return {
        "usd": None if legs is None else money(sum(u for _, _, u in legs)),
        "id": item.id,
        "broker": item.broker,
        "account": item.account,
        "kind": item.kind,
        "day": item.day.isoformat(),
        "amount": number(item.amount),
        "currency": item.currency,
        "source": item.source,
        "note": item.note,
        "symbol": item.symbol,
        "voided": item.voided,
        "counted": item.counted,
    }


def _view(db, owner_id):
    listed, questions, accounts, rates = history.load(db, owner_id)
    return {
        "accounts": [figures.figures(a, today()) for a in accounts],
        "items": [_item(i, rates) for i in listed],
        "questions": [
            {"manualId": mine.id, "reference": other.reference, "item": _item(mine, rates)}
            for mine, other in questions
        ],
    }


@router.get("")
def read_account(db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    return _view(db, owner.id)


@router.get("/history")
def read_history(broker: Broker, account: Account, db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    accounts = history.load(db, owner.id)[2]
    found = [a for a in accounts if (a.broker, a.account) == (broker, account)]
    if not found:
        raise HTTPException(404, "Not found.")
    return {"days": figures.day_by_day(found[0])}


def _shown(ratio):
    """Six places; a tiny loss rounds to 0, not "-0"."""
    if ratio is None:
        return None
    shown = number(ratio, 6)
    return "0" if shown == "-0" else shown


@router.get("/returns")
def read_period_return(
    broker: Broker,
    account: Account,
    db: Db,
    owner: Owner,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
):
    """The time-weighted return of a chosen period (CAP-P1-001; D10db-5)."""
    if end < start:
        raise RequestValidationError([{"loc": ("query", "to"), "type": "before_from"}])
    store.lock(db, owner.id, shared=True)
    accounts = history.load(db, owner.id)[2]
    found = [a for a in accounts if (a.broker, a.account) == (broker, account)]
    if not found:
        raise HTTPException(404, "Not found.")
    period = returns.between(found[0].points(), start, end)
    # money in or out that only the user says makes it approximate, as for the whole return
    told = any(start <= i.arrived <= end for i in found[0].unconfirmed())
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "firstDay": period.first and period.first.isoformat(),
        "lastDay": period.last and period.last.isoformat(),
        "return": _shown(period.total),
        "baseDay": period.base and period.base.isoformat(),
        "approximate": period.approximate or told,
        "why": period.why,
    }


def _candidates(found):
    """The items the app counts for an account, each in dollars, to set beside a difference."""
    book = found.book
    listed = []
    for item in book.items:
        legs = usd_of(item, book.rates)
        # borrow charged in cash is left out of the balance (the fees on trades count instead)
        if not legs or item.kind == "borrow":
            continue
        worth = sum((u for _, _, u in legs), ZERO)
        by_hand = ", added by hand" if item.source == "manual" else ""
        text = f"{item.kind} of {number(item.amount)} {item.currency}{by_hand}"
        listed.append(explain.Candidate(item.arrived, item.kind, worth, text))
    for fill in book.fills:
        # only the executions the balance counts (as ledger.balance does)
        if fill.commission and not fill.voided and fill.instrument_type in SCORED_TYPES:
            text = (
                f"commission of {number(fill.commission)} on {fill.side} "
                f"{number(fill.quantity)} {fill.symbol}"
            )
            day = trade_date(fill.executed_at)
            listed.append(explain.Candidate(day, "commission", -fill.commission, text))
    for day, amount in book.borrow:
        text = f"borrow fee of {number(amount)}"
        listed.append(explain.Candidate(day, "borrow", -amount, text))
    return listed


@router.get("/explain")
def read_explanation(broker: Broker, account: Account, db: Db, owner: Owner):
    """What may make up a difference from IBKR (CAP-P1-002; D10db-6). Changes nothing."""
    store.lock(db, owner.id, shared=True)
    accounts = history.load(db, owner.id)[2]
    found = [a for a in accounts if (a.broker, a.account) == (broker, account)]
    if not found:
        raise HTTPException(404, "Not found.")
    days = [(point.day, difference) for point, _, difference in found[0].days()]
    said = explain.explain(days, _candidates(found[0]))
    if said is None:
        return {
            "since": None,
            "change": None,
            "summary": None,
            "suggestions": [],
            "notCounted": [],
            "skipped": [],
        }
    # report lines a sync left out on runs covering that day
    runs = store.owned(SyncRun, owner.id).where(
        SyncRun.status == "ok",
        SyncRun.skipped.is_not(None),
        SyncRun.period_from <= said.since,
        SyncRun.period_to >= said.since,
    )
    skipped = sorted({line for run in db.scalars(runs) for line in run.skipped})
    near = lambda day: abs((day - said.since).days) <= explain.WINDOW  # noqa: E731
    later = found[0].on(said.since + timedelta(days=explain.WINDOW))
    held = [i for i in later.held_out if near(i.arrived)]
    return {
        "since": said.since.isoformat(),
        "change": None if said.change is None else money(said.change),
        "summary": said.summary,
        "suggestions": [
            {
                "date": c.day.isoformat(),
                "kind": c.kind,
                "amount": money(c.amount),
                "text": c.text,
                "close": c.close,
            }
            for c in said.suggestions
        ],
        "notCounted": [
            f"{i.kind} of {number(i.amount)} {i.currency} on {i.arrived}: no dollar rate"
            for i in held
        ],
        # a sync run does not say which account a line was for
        "skipped": skipped,
    }


def _saved(db, owner_id):
    db.flush()
    answer = _view(db, owner_id)
    db.commit()
    return answer


@router.post("/cash", status_code=201)
def add_item(body: CashBody, db: Db, owner: Owner):
    store.lock(db, owner.id)
    db.add(ManualCash(owner_id=owner.id, **body.model_dump()))
    return _saved(db, owner.id)


def _editable(db, owner_id, item_id):
    store.lock(db, owner_id)
    row = fetch(db, ManualCash, owner_id, item_id)
    if row.voided_at:
        raise HTTPException(409, "That item was voided.")
    return row


@router.put("/cash/{item_id}")
def change_item(item_id: UUID, body: CashBody, db: Db, owner: Owner):
    row = _editable(db, owner.id, item_id)
    values = body.model_dump()
    if any(getattr(row, name) != value for name, value in values.items() if name != "note"):
        # it is different money now, so what was said about look-alikes no longer holds
        said = store.owned(CashMatch, owner.id).where(CashMatch.manual_id == row.id)
        for match in db.scalars(said):
            db.delete(match)
    for name, value in values.items():
        setattr(row, name, value)
    return _saved(db, owner.id)


@router.post("/cash/{item_id}/void")
def void_item(item_id: UUID, db: Db, owner: Owner):
    _editable(db, owner.id, item_id).voided_at = now()
    return _saved(db, owner.id)


@router.post("/cash/{item_id}/match")
def answer_match(item_id: UUID, body: Match, db: Db, owner: Owner):
    _editable(db, owner.id, item_id)
    _, questions = items.load(db, owner.id)
    asked = [(m.id, o.reference) for m, o in questions]
    if (str(item_id), body.reference) not in asked:
        raise HTTPException(409, "There is no such question any more.")
    db.add(CashMatch(owner_id=owner.id, manual_id=item_id, **body.model_dump()))
    return _saved(db, owner.id)
