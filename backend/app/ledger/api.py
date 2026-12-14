"""The account: cash items, balances and the check against the broker."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, StringConstraints, model_validator

from app.journal import store
from app.journal.deps import Db, Owner, fetch
from app.journal.schemas import Account, Broker, Input, Notes, Number
from app.journal.views import money, number
from app.ledger import figures, history, items
from app.ledger.balance import usd_of
from app.ledger.models import CashMatch, ManualCash
from app.models import now
from app.sync.connector import CURRENCIES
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
