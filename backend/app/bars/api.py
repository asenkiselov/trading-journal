"""Daily price bars: upload, and which ones the app still needs (API-P1-001; D10c-1, D10c-7).

An upload is checked whole and saved whole or not at all. A day sent again replaces its values.
"""

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import APIRouter
from fastapi.exceptions import RequestValidationError
from pydantic import AfterValidator, Field, ValidationInfo, field_validator
from sqlalchemy import and_, or_, select, tuple_

from app.bars import needed
from app.bars.models import PriceBar
from app.calendar import is_trading_day, trading_days_after
from app.journal import store
from app.journal.deps import Actor, Db, Owner
from app.journal.grouping import EASTERN
from app.journal.schemas import Input, Positive
from app.journal.views import Journal
from app.ledger import history
from app.rules.api import Ticker
from app.rules.bans import ticker_key

router = APIRouter(prefix="/api/bars")

MAX_BARS = 2000
MAX_RANGES = 200
BENCHMARK = "SPY"


# the column keeps 6 places; a price is rounded to them before it is compared or saved
PLACES = Decimal("0.000001")


def _market_day(day):
    if not is_trading_day(day):
        raise ValueError("not a US trading day")
    if day > needed.last_complete_day(needed.now()):
        raise ValueError("the session of that day has not closed yet")
    return day


def _six_places(price):
    # the same rounding as every figure the app shows
    kept = price.quantize(PLACES, rounding=ROUND_HALF_UP)
    if kept <= 0:
        raise ValueError("a price under 0.000001")
    return kept


Price = Annotated[Positive, AfterValidator(_six_places)]


class BarIn(Input):
    # high is checked last, against the prices before it
    symbol: Ticker
    day: Annotated[date, AfterValidator(_market_day)]
    open: Price
    low: Price
    close: Price
    high: Price
    volume: Annotated[int, Field(ge=0, le=10**15)] | None = None

    @field_validator("low")
    @classmethod
    def _low(cls, low, info: ValidationInfo):
        if "open" in info.data and low > info.data["open"]:
            raise ValueError("low is above open")
        return low

    @field_validator("close")
    @classmethod
    def _close(cls, close, info: ValidationInfo):
        if "low" in info.data and close < info.data["low"]:
            raise ValueError("close is below low")
        return close

    @field_validator("high")
    @classmethod
    def _high(cls, high, info: ValidationInfo):
        others = [info.data[name] for name in ("open", "low", "close") if name in info.data]
        if any(high < price for price in others):
            raise ValueError("high is below another price")
        return high

    @property
    def key(self):
        # one spelling per ticker, as trades and bans are matched ("X B", "X.B", "X-B")
        return ticker_key(self.symbol)


class BarsIn(Input):
    bars: Annotated[list[BarIn], Field(min_length=1, max_length=MAX_BARS)]


PRICES = ("open", "high", "low", "close")


def _same(row, bar):
    return all(getattr(row, n) == getattr(bar, n) for n in PRICES) and row.volume == bar.volume


@router.post("")
def upload(sent: BarsIn, db: Db, owner: Owner, author: Actor):
    seen = {}
    for index, bar in enumerate(sent.bars):
        key = (bar.key, bar.day)
        if key in seen:
            raise RequestValidationError(
                [{"loc": ("body", "bars", index, "day"), "type": "repeated_in_upload"}]
            )
        seen[key] = index
    store.lock(db, owner.id)
    query = store.owned(PriceBar, owner.id).where(
        tuple_(PriceBar.symbol, PriceBar.day).in_(list(seen))
    )
    held = {(row.symbol, row.day): row for row in db.scalars(query)}
    counts = {"added": 0, "updated": 0, "unchanged": 0}
    for bar in sent.bars:
        row = held.get((bar.key, bar.day))
        if row is None:
            db.add(PriceBar(owner_id=owner.id, symbol=bar.key, day=bar.day, author=author,
                            **{n: getattr(bar, n) for n in (*PRICES, "volume")}))  # fmt: skip
            counts["added"] += 1
        elif _same(row, bar):
            counts["unchanged"] += 1
        else:
            for name in (*PRICES, "volume"):
                setattr(row, name, getattr(bar, name))
            row.author, row.updated_at = author, datetime.now(EASTERN)
            counts["updated"] += 1
    db.commit()
    return counts


def wanted_ranges(trades, ledger_accounts, last_day):
    """What exit quality and the S&P line read: each closed trade's days, and SPY's."""
    wanted = []
    for item, _ in trades:
        if item["status"] == "closed" and item["exitDate"]:
            exit_day = date.fromisoformat(item["exitDate"])
            end = trading_days_after(exit_day, 10)
            first = date.fromisoformat(item["entryDate"])
            wanted.append((ticker_key(item["symbol"]), first, end))
    firsts = [points[0].day for points in (a.points() for a in ledger_accounts) if points]
    if firsts:
        # the line starts from the last close on or before the curve's first day
        start = min(firsts)
        while not is_trading_day(start):
            start -= timedelta(days=1)
        wanted.append((BENCHMARK, start, last_day))
    return wanted


def _trades(db, owner_id):
    """Only what `needed` reads: each trade's summary, and the accounts' value history."""
    store.lock(db, owner_id, shared=True)
    journal = Journal(db, owner_id)
    trades = []
    for row in journal.rows():
        trade, result, _, _ = journal.evaluate(row)
        trades.append((journal.summary(row, trade, result), result))
    _, _, ledger_accounts, _ = history.load(db, owner_id)
    return trades, ledger_accounts


def windows(wanted):
    """One date window per symbol, so the held bars read are only those that can count."""
    spans = {}
    for symbol, start, end in wanted:
        low, high = spans.get(symbol, (start, end))
        spans[symbol] = (min(low, start), max(high, end))
    return or_(*(
        and_(PriceBar.symbol == symbol, PriceBar.day.between(start, end))
        for symbol, (start, end) in spans.items()
    ))  # fmt: skip


@router.get("/needed")
def list_needed(db: Db, owner: Owner):
    trades, ledger_accounts = _trades(db, owner.id)
    last_day = needed.last_complete_day(needed.now())
    wanted = wanted_ranges(trades, ledger_accounts, last_day)
    held = set()
    if wanted:
        query = select(PriceBar.symbol, PriceBar.day).where(
            PriceBar.owner_id == owner.id, windows(wanted)
        )
        held = {(symbol, day) for symbol, day in db.execute(query)}
    ranges = needed.missing(wanted, held, last_day)
    return {"ranges": ranges[:MAX_RANGES], "more": len(ranges) > MAX_RANGES}
