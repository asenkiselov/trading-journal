"""Limits, bans and sectors, and the checks of one trade (spec 4)."""

from datetime import date
from decimal import ROUND_FLOOR, Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AfterValidator, StringConstraints, model_validator
from sqlalchemy import select

from app.journal import store
from app.journal.deps import Db, Owner, fetch
from app.journal.grouping import SCORED_TYPES, trade_date
from app.journal.models import FillRecord
from app.journal.schemas import Input, Reason, no_nul
from app.journal.views import money
from app.models import now
from app.rules import bans, evaluate, progress, room
from app.rules.bans import ticker_key
from app.rules.breaks import refresh
from app.rules.facts import CANNOT
from app.rules.limits import Tier, as_text
from app.rules.models import BreakCheck, BreakRow, LimitSet, TickerBan, TickerSector
from app.sync.models import ConnectionRow
from app.sync.run import today

router = APIRouter(prefix="/api/rules")


class NewLimits(Input):
    based_on: UUID | None  # the set the user was looking at
    active: Literal["drawdown", "normal"]
    drawdown: Tier
    normal: Tier


Ticker = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        # share classes are written in several ways; a name that no broker uses is refused
        pattern=r"^[A-Za-z0-9][A-Za-z0-9 ./+'-]{0,39}$",
    ),
]


class NewBan(Input):
    symbol: Ticker
    from_date: date
    until_date: date
    reason: Reason

    @model_validator(mode="after")
    def _forward(self):
        if self.from_date < today():
            raise ValueError("a ban cannot be backdated")
        if self.until_date < self.from_date:
            raise ValueError("the ban ends before it starts")
        return self


class SectorChange(Input):
    symbol: Ticker
    # empty: none
    sector: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=60), AfterValidator(no_nul)
    ]


def _current(db, owner_id):
    query = store.owned(LimitSet, owner_id).order_by(LimitSet.seq.desc()).limit(1)
    return db.scalars(query).first()


def _ban(ban):
    return {
        "id": str(ban.id),
        "symbol": ban.symbol,
        "fromDate": ban.from_date.isoformat(),
        "untilDate": ban.until_date.isoformat(),
        "reason": ban.reason,
        "savedAt": ban.saved_at.isoformat(),
        "endedAt": ban.ended_at and ban.ended_at.isoformat(),
        "status": bans.status(ban, today()),
    }


def _sectors(db, owner_id):
    """Every ticker traded, and any other that was given a sector."""
    traded = select(FillRecord.symbol).where(
        FillRecord.owner_id == owner_id,
        FillRecord.instrument_type.in_(SCORED_TYPES),
        FillRecord.voided_at.is_(None),
        FillRecord.cancelled_at.is_(None),
    )
    found = {ticker_key(symbol): (symbol, None) for symbol in db.scalars(traded.distinct())}
    for row in db.scalars(store.owned(TickerSector, owner_id)):
        symbol, _ = found.get(row.symbol, (row.symbol, None))
        found[row.symbol] = (symbol, row.sector)
    return [{"symbol": symbol, "sector": sector} for symbol, sector in sorted(found.values())]


def _view(db, owner_id):
    current = _current(db, owner_id)
    listed = store.owned(TickerBan, owner_id).order_by(TickerBan.seq.desc())
    return {
        "limits": current
        and {
            "id": str(current.id),
            "active": current.active,
            "savedAt": current.saved_at.isoformat(),
            "drawdown": current.drawdown,
            "normal": current.normal,
        },
        "bans": [_ban(b) for b in db.scalars(listed)],
        "sectors": _sectors(db, owner_id),
    }


def _saved(db, owner_id):
    refresh(db, owner_id)
    answer = _view(db, owner_id)
    db.commit()
    return answer


@router.get("")
def read_rules(db: Db, owner: Owner):
    store.lock(db, owner.id, shared=True)
    return _view(db, owner.id)


@router.post("/limits", status_code=201)
def save_limits(body: NewLimits, db: Db, owner: Owner):
    store.lock(db, owner.id)
    current = _current(db, owner.id)
    if (current and current.id) != body.based_on:
        raise HTTPException(409, "The limits were changed elsewhere. Reload the page first.")
    db.add(
        LimitSet(
            owner_id=owner.id,
            active=body.active,
            drawdown=as_text(body.drawdown),
            normal=as_text(body.normal),
            # taken after the lock, so that sets are dated in the order they were saved
            saved_at=now(),
        )
    )
    return _saved(db, owner.id)


@router.post("/bans", status_code=201)
def add_ban(body: NewBan, db: Db, owner: Owner):
    store.lock(db, owner.id)
    db.add(TickerBan(owner_id=owner.id, saved_at=now(), **body.model_dump()))
    return _saved(db, owner.id)


@router.post("/bans/{ban_id}/end")
def end_ban(ban_id: UUID, db: Db, owner: Owner):
    store.lock(db, owner.id)
    ban = fetch(db, TickerBan, owner.id, ban_id)
    if bans.status(ban, today()) == "ended":
        raise HTTPException(409, "That ban has already ended.")
    ban.ended_at = now()
    return _saved(db, owner.id)


@router.put("/sectors")
def set_sector(body: SectorChange, db: Db, owner: Owner):
    store.lock(db, owner.id)
    key = ticker_key(body.symbol)
    query = store.owned(TickerSector, owner.id).where(TickerSector.symbol == key)
    row = db.scalars(query).first()
    if row and body.sector:
        row.sector = body.sector
    elif row:
        db.delete(row)
    elif body.sector:
        db.add(TickerSector(owner_id=owner.id, symbol=key, sector=body.sector))
    return _saved(db, owner.id)


def _text(value):
    return None if value is None else evaluate.figure(value)


def _room_view(found):
    until = found["pauseUntil"]
    items = [
        i
        | {name: _text(i[name]) for name in ("limit", "used")}
        | {"left": _floor(i["left"])}
        | {name: money(i[name]) for name in ("usedUsd", "leftUsd")}
        for i in found["items"]
    ]
    return found | {"items": items, "pauseUntil": until and until.isoformat()}


def _floor(value):
    """Never shown as more than there is."""
    if isinstance(value, Decimal):
        value = value.quantize(Decimal("1E-8"), ROUND_FLOOR)
    return _text(value)


@router.get("/room")
def read_room(db: Db, owner: Owner):
    """What the next new trade may still add, per account, from what the journal holds."""
    store.lock(db, owner.id, shared=True)
    facts, _ = evaluate.load(db, owner.id)
    current, at = _current(db, owner.id), now()
    return {
        "at": at.isoformat(),
        "limitsSet": current is not None,
        "tier": current and current.active,
        "syncedAt": facts.synced_at and facts.synced_at.isoformat(),
        "accounts": [_room_view(found) for found in room.rooms(facts, at)],
    }


@router.get("/progress")
def read_progress(db: Db, owner: Owner):
    """The two goals on the way to the normal tier."""
    store.lock(db, owner.id, shared=True)
    facts, _ = evaluate.load(db, owner.id)
    check, problems, listed = db.get(BreakCheck, owner.id), [], set()
    if check is None or check.checked_at is None:
        problems.append("the trades have not been checked yet")
    elif check.failed_at:
        # the stored list may be out of date, and checking again could fail the same way
        problems.append("the last check failed")
    else:
        listed = {found["tradeId"] for found in check.unknown}
    connected = db.scalars(store.owned(ConnectionRow, owner.id)).first() is not None
    if connected and not facts.synced_at:
        problems.append("the broker has never synced")
    if (
        facts.synced_at
        and (gap := (today() - trade_date(facts.synced_at)).days) > progress.SYNC_GAP
    ):
        problems.append(f"no good sync for {gap} days")
    unknown = [
        (mine.trade.symbol, trade_date(c.at))
        for mine in facts.trades
        if str(mine.id) in listed
        for c in evaluate.checks(facts, mine)
        if c.status == CANNOT and not c.retrospective
    ]
    saved = facts.limits.saved
    breaks = db.scalars(store.owned(BreakRow, owner.id)).all()
    days = progress.days_without_break(
        saved[0].at if saved else None, breaks, unknown, problems, today()
    )
    results = progress.results(facts)
    figures = ("winRate", "ratio", "result")
    return {
        "days": days | {"since": days["since"] and days["since"].isoformat()},
        "results": results
        | {name: _text(results[name]) for name in figures}
        | {"goal": str(results["goal"])},
    }


@router.get("/checks")
def read_checks(trade_id: Annotated[UUID, Query(alias="tradeId")], db: Db, owner: Owner):
    """The results for one trade. A voided trade is not judged."""
    store.lock(db, owner.id, shared=True)
    facts, rows = evaluate.load(db, owner.id)
    if trade_id not in rows:
        raise HTTPException(404, "Not found.")
    mine = next((t for t in facts.trades if t.id == trade_id), None)
    return {
        "tradeId": str(trade_id),
        "judged": mine is not None,
        "limitsSet": bool(facts.limits.saved),
        "retrospective": bool(mine and evaluate.is_retrospective(facts, mine)),
        "checks": [evaluate.view(c) for c in evaluate.checks(facts, mine)] if mine else [],
    }
