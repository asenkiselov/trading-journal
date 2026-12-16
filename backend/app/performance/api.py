"""GET /api/statistics: trade figures for a filter, account figures, and whether they are
provisional (PERF-P0-001 to 004, 007 to 009; D9a-1, D9a-6, D9a-7)."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.exceptions import RequestValidationError

from app.journal import store
from app.journal.deps import Db, Owner
from app.journal.views import Journal, money
from app.ledger import figures, history
from app.ledger.balance import ZERO
from app.performance import stats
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


@router.get("/statistics")
def read_statistics(
    db: Db,
    owner: Owner,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    setup_id: Annotated[UUID | None, Query(alias="setupId")] = None,
    direction: Literal["long", "short"] | None = None,
):
    if start and end and end < start:
        raise RequestValidationError([{"loc": ("query", "to"), "type": "before_from"}])
    store.lock(db, owner.id, shared=True)
    journal = Journal(db, owner.id)
    picked, items = [], []
    for row in journal.rows():
        trade, result, _, _ = journal.evaluate(row)
        item = journal.summary(row, trade, result)
        if item["status"] == "voided":
            continue
        items.append(item)
        if not _wanted(item, direction, setup_id):
            continue
        exited = item["exitDate"] and date.fromisoformat(item["exitDate"])
        # closed trades by exit date; open ones are those open now (D9a-1)
        if result.result == "open" or _in_range(exited, start, end):
            picked.append(result)

    _, _, ledger_accounts, _ = history.load(db, owner.id)
    on = today()
    dates = _trade_dates(items)
    accounts = [_account(a, on, dates) for a in ledger_accounts]
    reasons = _reasons(status(db, owner.id, on), accounts)
    return {
        "filter": {
            "from": start and start.isoformat(),
            "to": end and end.isoformat(),
            "setupId": setup_id and str(setup_id),
            "direction": direction,
        },
        "trades": stats.figures(picked),
        "accounts": accounts,
        "provisional": {"provisional": bool(reasons), "reasons": reasons},
    }
