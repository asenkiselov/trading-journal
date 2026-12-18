"""GET /api/statistics: trade figures for a filter, account figures, and whether they are
provisional (PERF-P0-001 to 004, 007 to 009; D9a-1, D9a-6, D9a-7)."""

from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from sqlalchemy import select

from app.bars import api as bars_api
from app.bars import needed
from app.bars.models import PriceBar
from app.journal import store
from app.journal.deps import Db, Owner
from app.journal.models import MistakeTag, TradeMistakeTag
from app.journal.views import Journal, money
from app.ledger import figures, history
from app.ledger.balance import ZERO
from app.performance import (
    balances,
    benchmark,
    breakdowns,
    equity,
    exits,
    mistakes,
    periods,
    stats,
)
from app.plans.models import Plan
from app.rules.bans import ticker_key
from app.rules.models import BreakCheck, BreakRow, TickerSector
from app.sync.run import today
from app.sync.status import status

router = APIRouter(prefix="/api")


def _wanted(item, direction, setup_id):
    return (not direction or item["direction"] == direction) and (
        not setup_id or (item["setup"] and item["setup"]["id"] == str(setup_id))
    )


def _in_range(day, start, end):
    return day is not None and (not start or day >= start) and (not end or day <= end)


def _trade_dates(items):
    """First entry and last entry or exit per account, from the trades themselves."""
    found = {}
    for item in items:
        key = (item["broker"], item["account"])
        days = [item["entryDate"], item["exitDate"] or item["entryDate"]]
        first, last = found.get(key, (days[0], days[1]))
        found[key] = (min(first, days[0]), max(last, days[1]))
    return found


def _account(account, as_of, dates):
    shown = figures.figures(account, as_of)
    flows = [amount for day, amount in account.flows() if day.isoformat() <= shown["asOf"]]
    first, last = dates.get((account.broker, account.account), (None, None))
    return shown | {
        "unfiltered": True,
        "deposits": money(sum((a for a in flows if a > 0), ZERO)),
        "withdrawals": money(sum((a for a in flows if a < 0), ZERO)),
        "firstTradeDate": first,
        "lastTradeDate": last,
    }


def _plural(count, one, many):
    return f"{count} {one if count == 1 else many}"


def _reasons(sync, accounts):
    """Each open warning in words (D-015): while any is open, the figures may still change."""
    warnings = sync["warnings"]
    said = []
    if warnings["positions"]:
        said.append(_plural(len(warnings["positions"]), "position differs", "positions differ")
                    + " from the broker.")  # fmt: skip
    if warnings["unassignedFees"]:
        said.append(_plural(len(warnings["unassignedFees"]), "borrow fee is", "borrow fees are")
                    + " not matched to a trade.")  # fmt: skip
    if warnings["possibleDuplicates"]:
        said.append(_plural(len(warnings["possibleDuplicates"]), "fill may be", "fills may be")
                    + " typed twice.")  # fmt: skip
    if warnings["hiddenTrades"]:
        said.append(_plural(len(warnings["hiddenTrades"]), "trade's fills", "trades' fills")
                    + " no longer count.")  # fmt: skip
    if warnings["skipped"]:
        said.append(_plural(len(warnings["skipped"]), "broker line was", "broker lines were")
                    + " skipped.")  # fmt: skip
    if warnings["token"] and warnings["token"].get("rejected"):
        said.append("The broker refused the token, so the last sync failed.")
    for account in accounts:
        name = f"{account['broker']} {account['account']}"
        said += [f"{name}: {problem}" for problem in account["problems"]]
    return said


def _load(db, owner_id):
    """The owner's trades that count, ledger accounts, account figures and provisional state."""
    store.lock(db, owner_id, shared=True)
    journal = Journal(db, owner_id)
    trades = []
    for row in journal.rows():
        trade, result, _, _ = journal.evaluate(row)
        item = journal.summary(row, trade, result)
        if item["status"] != "voided":
            trades.append((item, result))
    _, _, ledger_accounts, _ = history.load(db, owner_id)
    on = today()
    dates = _trade_dates([item for item, _ in trades])
    accounts = [_account(a, on, dates) for a in ledger_accounts]
    reasons = _reasons(status(db, owner_id, on), accounts)
    return trades, ledger_accounts, accounts, on, {"provisional": bool(reasons), "reasons": reasons}


Setup = Annotated[UUID | None, Query(alias="setupId")]
Direction = Literal["long", "short"] | None
Broker = Annotated[str | None, Query(max_length=20)]
AccountName = Annotated[str | None, Query(max_length=32)]


def _ordered(start, end):
    if start and end and end < start:
        raise RequestValidationError([{"loc": ("query", "to"), "type": "before_from"}])


def _picked(trades, start, end, setup_id, direction):
    """Closed trades by exit date; open ones are those open now (D9a-1)."""
    picked = []
    for item, result in trades:
        if not _wanted(item, direction, setup_id):
            continue
        exited = item["exitDate"] and date.fromisoformat(item["exitDate"])
        if result.result == "open" or _in_range(exited, start, end):
            picked.append((item, result))
    return picked


def _summary_filter(start, end, setup_id, direction):
    return {
        "from": start and start.isoformat(),
        "to": end and end.isoformat(),
        "setupId": setup_id and str(setup_id),
        "direction": direction,
    }


From = Annotated[date | None, Query(alias="from")]
To = Annotated[date | None, Query(alias="to")]


@router.get("/statistics")
def read_statistics(
    db: Db,
    owner: Owner,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    setup_id: Setup = None,
    direction: Direction = None,
):
    _ordered(start, end)
    trades, _, accounts, _, provisional = _load(db, owner.id)
    picked = [result for _, result in _picked(trades, start, end, setup_id, direction)]
    return {
        "filter": _summary_filter(start, end, setup_id, direction),
        "trades": stats.figures(picked),
        "accounts": accounts,
        "provisional": provisional,
    }


def _named(broker, account):
    """Both the broker and the account, or neither."""
    if bool(broker) != bool(account):
        missing = "account" if broker else "broker"
        raise RequestValidationError([{
            "loc": ("query", missing), "type": "missing",
            "msg": "Give both the broker and the account, or neither.",
        }])  # fmt: skip
    return (broker, account) if broker else None


def _picked_account(ledger_accounts, named):
    if named is None:
        return None
    found = next((a for a in ledger_accounts if (a.broker, a.account) == named), None)
    if found is None:
        raise HTTPException(404, "There is no such account.")
    return found


def _closed(trades, named, direction=None, setup_id=None):
    """(exit date, result) of the closed trades wanted, in the named account if one is named."""
    return [
        (date.fromisoformat(item["exitDate"]), result)
        for item, result in trades
        if result.result != "open"
        and (named is None or (item["broker"], item["account"]) == named)
        and _wanted(item, direction, setup_id)
    ]


def _names(ledger_accounts):
    """The accounts there are, for the screen's account picker."""
    return [{"broker": a.broker, "account": a.account} for a in ledger_accounts]


def _first(closed):
    return min((day for day, _ in closed), default=None)


def _filter(setup_id, direction, named):
    return {
        "setupId": setup_id and str(setup_id),
        "direction": direction,
        "broker": named and named[0],
        "account": named and named[1],
    }


@router.get("/statistics/weekly")
def read_weekly(
    db: Db,
    owner: Owner,
    setup_id: Setup = None,
    direction: Direction = None,
    broker: Broker = None,
    account: AccountName = None,
):
    named = _named(broker, account)
    trades, ledger_accounts, _, on, provisional = _load(db, owner.id)
    _picked_account(ledger_accounts, named)
    # every week from the first trade closed in the account(s), whatever the filters (D9b-1)
    first = _first(_closed(trades, named))
    rows = periods.weeks(_closed(trades, named, direction, setup_id), on, first)
    return {
        "filter": _filter(setup_id, direction, named),
        "accounts": _names(ledger_accounts),
        "weeks": rows,
        "provisional": provisional,
    }


@router.get("/statistics/monthly")
def read_monthly(
    db: Db,
    owner: Owner,
    setup_id: Setup = None,
    direction: Direction = None,
    broker: Broker = None,
    account: AccountName = None,
):
    named = _named(broker, account)
    trades, ledger_accounts, _, on, provisional = _load(db, owner.id)
    picked = _picked_account(ledger_accounts, named)
    # balances are one account's: the one named, or the only one there is (D9b-3)
    held = picked or (ledger_accounts[0] if len(ledger_accounts) == 1 else None)
    everything = _closed(trades, named)
    firsts = [d for d in (_first(everything),) if d]
    if held is not None:
        values = [(v.day, v.total) for v in held.dollars()]
        firsts += [d for d, _ in values[:1]]
    rows = periods.months(
        _closed(trades, named, direction, setup_id), on, min(firsts, default=None)
    )
    if held is not None:
        # the account's own closed trades, never filtered: balances are the account's
        own = [(day, r.net_cents) for day, r in _closed(trades, (held.broker, held.account))]
        starts = [date.fromisoformat(f"{row['month']}-01") for row in rows]
        shown = balances.monthly(starts, values, held.flows(), own, on)
        for row, balance in zip(rows, shown, strict=True):
            row["balance"] = {k: v for k, v in balance.items() if k != "month"}
    else:
        for row in rows:
            row["balance"] = None
    return {
        "filter": _filter(setup_id, direction, named),
        "balancesFor": held and {"broker": held.broker, "account": held.account},
        "accounts": _names(ledger_accounts),
        "months": rows,
        "provisional": provisional,
    }


@router.get("/statistics/exit-quality")
def read_exit_quality(
    db: Db,
    owner: Owner,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    setup_id: Setup = None,
    direction: Direction = None,
):
    """Best and worst price while open and the move after the exit, closed trades only."""
    _ordered(start, end)
    trades, _, _, _, provisional = _load(db, owner.id)
    picked = [
        (item, result)
        for item, result in _picked(trades, start, end, setup_id, direction)
        if result.result != "open"
    ]
    held = [(item, _held(item, result)) for item, result in picked]
    bars = _bars_for(db, owner.id, [(ticker_key(item["symbol"]), h) for item, h in held])
    last_day = needed.last_complete_day(needed.now())
    rows = []
    for item, h in held:
        figures = exits.quality(h, bars.get(ticker_key(item["symbol"]), {}), last_day)
        rows.append(
            {
                "id": item["id"],
                "symbol": item["symbol"],
                "direction": item["direction"],
                "entryDate": item["entryDate"],
                "exitDate": item["exitDate"],
                "afterDate": exits.after_day(h).isoformat(),
                "countsForR": h.risk is not None,
            }
            | figures
        )
    # newest exit first; on the same day, by symbol A to Z
    rows.sort(key=lambda r: r["symbol"])
    rows.sort(key=lambda r: r["exitDate"], reverse=True)
    return {
        "filter": _summary_filter(start, end, setup_id, direction),
        "trades": [exits.shown(row) for row in rows],
        **exits.summary(rows),
        "provisional": provisional,
    }


def _held(item, result):
    return exits.Held(
        direction=item["direction"],
        avg_entry=result.avg_entry,
        avg_exit=result.avg_exit,
        quantity=result.quantity,
        # R only for a trade that counts for R everywhere else (D9a, D10c-5)
        risk=result.risk if result.r is not None else None,
        first=date.fromisoformat(item["entryDate"]),
        last=date.fromisoformat(item["exitDate"]),
    )


def _bars_for(db, owner_id, keyed):
    """Every bar the trades read, in one query: symbol key -> day -> Bar."""
    if not keyed:
        return {}
    wanted = [(key, h.first, exits.after_day(h)) for key, h in keyed]
    query = select(
        PriceBar.symbol, PriceBar.day, PriceBar.high, PriceBar.low, PriceBar.close
    ).where(PriceBar.owner_id == owner_id, bars_api.windows(wanted))
    found = {}
    for symbol, day, high, low, close in db.execute(query):
        found.setdefault(symbol, {})[day] = exits.Bar(high=high, low=low, close=close)
    return found


@router.get("/statistics/equity")
def read_equity(db: Db, owner: Owner, broker: Broker = None, account: AccountName = None):
    named = _named(broker, account)
    _, ledger_accounts, accounts, _, provisional = _load(db, owner.id)
    picked = _picked_account(ledger_accounts, named)
    # approximate as the summary says it, typed money the broker has not confirmed included
    approximate = {(a["broker"], a["account"]): a["approximate"] for a in accounts}
    shown = []
    for a in [picked] if picked else ledger_accounts:
        curve = equity.equity(a.points())
        days = [date.fromisoformat(p["date"]) for p in curve["points"]]
        line, missing = benchmark.benchmark(days, _spy_closes(db, owner.id, days))
        for point, sp_return in zip(curve["points"], line, strict=True):
            point["spReturn"] = sp_return
        shown.append(
            {
                "broker": a.broker,
                "account": a.account,
                "approximate": approximate[(a.broker, a.account)],
            }
            | curve
            | {"benchmark": BENCHMARK | {"missingDays": missing}}
        )
    return {"accounts": shown, "provisional": provisional}


BENCHMARK = {"symbol": "SPY", "label": "S&P 500 (SPY)"}
# how far before the curve's first day a close may be, to start the line on a holiday or weekend
START_LOOKBACK = timedelta(days=10)


def _spy_closes(db, owner_id, days):
    if not days:
        return {}
    query = select(PriceBar.day, PriceBar.close).where(
        PriceBar.owner_id == owner_id,
        PriceBar.symbol == BENCHMARK["symbol"],
        PriceBar.day.between(days[0] - START_LOOKBACK, days[-1]),
    )
    return dict(db.execute(query).all())


@router.get("/statistics/breakdowns")
def read_breakdowns(
    db: Db,
    owner: Owner,
    start: From = None,
    end: To = None,
    setup_id: Setup = None,
    direction: Direction = None,
):
    _ordered(start, end)
    trades, _, _, _, provisional = _load(db, owner.id)
    sectors = {r.symbol: r.sector for r in db.scalars(store.owned(TickerSector, owner.id))}
    pairs = [
        (
            breakdowns.Facts(
                setup=item["setup"] and (item["setup"]["id"], item["setup"]["name"]),
                sector=sectors.get(ticker_key(item["symbol"])),
                direction=item["direction"],
                entry=date.fromisoformat(item["entryDate"]),
            ),
            result,
        )
        for item, result in _picked(trades, start, end, setup_id, direction)
    ]
    return {
        "filter": _summary_filter(start, end, setup_id, direction),
        "groups": breakdowns.breakdowns(pairs),
        "provisional": provisional,
    }


def _marks(db, owner_id):
    """Each trade's open breaks, mistake tags and plan link: each table read once.

    A retrospective break, from before any limits were saved, was no rule the trader could follow
    then, so it does not count (D9c-7).
    """
    rules, tags, linked = {}, {}, set()
    open_breaks = store.owned(BreakRow, owner_id).where(
        BreakRow.cleared_at.is_(None),
        BreakRow.trade_id.is_not(None),
        BreakRow.retrospective.is_(False),
    )
    for found in db.scalars(open_breaks):
        rules.setdefault(str(found.trade_id), set()).add(found.rule)
    names = {t.id: t.name for t in db.scalars(store.owned(MistakeTag, owner_id))}
    for link in db.scalars(store.owned(TradeMistakeTag, owner_id)):
        if link.tag_id in names:
            tags.setdefault(str(link.trade_id), set()).add((str(link.tag_id), names[link.tag_id]))
    plans = store.owned(Plan, owner_id).where(Plan.trade_id.is_not(None))
    linked = {str(plan.trade_id) for plan in db.scalars(plans)}

    def marks_of(trade_id):
        return mistakes.Marks(
            rules=frozenset(rules.get(trade_id, ())),
            tags=frozenset(tags.get(trade_id, ())),
            linked=trade_id in linked,
        )

    return marks_of


@router.get("/statistics/mistakes")
def read_mistakes(
    db: Db,
    owner: Owner,
    start: From = None,
    end: To = None,
    setup_id: Setup = None,
    direction: Direction = None,
):
    _ordered(start, end)
    trades, _, _, _, provisional = _load(db, owner.id)
    marks_of = _marks(db, owner.id)
    picked = _picked(trades, start, end, setup_id, direction)
    pairs = [(marks_of(item["id"]), result) for item, result in picked]
    closed = {item["id"] for item, result in picked if result.result != "open"}
    reasons = provisional["reasons"] + _unchecked(db, owner.id, closed)
    return {
        "filter": _summary_filter(start, end, setup_id, direction),
        **mistakes.mistakes(pairs),
        "provisional": {"provisional": bool(reasons), "reasons": reasons},
    }


def _unchecked(db, owner_id, closed):
    """A trade the rules could not check counts as clean: say so, and when checking failed."""
    check = db.scalars(store.owned(BreakCheck, owner_id)).first()
    if check is None or check.checked_at is None:
        return ["The trades have not been checked against the rules yet."]
    said = []
    if check.failed_at:
        said.append("The last rule check failed, so some breaks may be missing.")
    count = len({found["tradeId"] for found in check.unknown or []} & closed)
    if count:
        said.append(
            f"{_plural(count, 'trade', 'trades')} could not be checked for every rule, so "
            f"{'it' if count == 1 else 'they'} may count as clean."
        )
    return said
