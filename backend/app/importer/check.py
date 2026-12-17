"""The workbook's own monthly totals against the app's, and what differs (spec 6 §10; D10a-1, 2).

The workbook's side is its trade log rows, by the month of their final date, each rounded to the
cent as the workbook shows it; the app's is its closed trades, by exit month (D9a-1), worked out
by `stats.figures`. Only the workbook's period is compared: app trades closed in months without a
workbook row are counted aside. Every trade or row behind a difference is named in each month it
touches, so a month that does not agree always says why.
"""

from decimal import ROUND_HALF_UP, Decimal

from app.journal.grouping import trade_date
from app.journal.views import money
from app.performance.periods import month_of
from app.performance.stats import figures

CENT = Decimal("0.01")
ZERO = Decimal(0)
# what a month lists; "merged" explains a count difference and is not one itself (D-005)
DIFFERENCES = ("tradesDiffer", "rowsWithoutTrade", "tradesWithoutRow")
DETAILS = (*DIFFERENCES, "merged")
LEFT_OUT = (
    "skipped", "unreadable", "open", "withoutNet", "withoutFinalDate", "finalDateUnreadable",
    "appOutsidePeriod",
)  # fmt: skip
WHY_OUT = {
    "open": "the workbook row is open",
    "withoutNet": "a workbook row has no net result",
    "withoutFinalDate": "a workbook row has no final date stored: upload the workbook again",
    "finalDateUnreadable": "a workbook row's final date is not a date",
}


def cents(value):
    return value.quantize(CENT, ROUND_HALF_UP)


def _workbook(nets):
    return {
        "trades": len(nets),
        "wins": sum(1 for c in nets if c > 0),
        "losses": sum(1 for c in nets if c < 0),
        "breakEven": sum(1 for c in nets if c == 0),
        "net": money(sum(nets, ZERO)),
    }


def _app(results):
    shown = figures(results)
    counts = shown["counts"]
    return {
        "trades": counts["closed"],
        "wins": counts["wins"],
        "losses": counts["losses"],
        "breakEven": counts["breakEven"],
        "net": shown["net"],
    }


def _compared(nets, results, details):
    workbook, app = _workbook(nets), _app(results)
    difference = Decimal(app["net"]) - Decimal(workbook["net"])
    listed = {kind: [item for k, item in details if k == kind] for kind in DETAILS}
    # rows the app made one trade of: one trade fewer for each row past the first
    merged = sum(item["rows"] - 1 for item in listed["merged"])
    counts = workbook["trades"] - app["trades"] == merged and (
        merged or all(workbook[k] == app[k] for k in ("wins", "losses", "breakEven"))
    )
    return {
        "workbook": workbook,
        "app": app,
        "difference": {"trades": app["trades"] - workbook["trades"], "net": money(difference)},
        "agrees": difference == 0 and counts and not any(listed[k] for k in DIFFERENCES),
        **listed,
    }


def compare(rows, trades, details, overall=None):
    """`rows` (final date, net in cents), `trades` (exit date, result) of closed ones, `details`
    (date, kind, item) by month, `overall` (kind, item) for the whole period (default: the
    details). Months newest first."""
    months = {}
    for day, value in rows:
        months.setdefault(month_of(day)[0], ([], [], []))[0].append(value)
    for day, result in trades:
        months.setdefault(month_of(day)[0], ([], [], []))[1].append(result)
    for day, kind, item in details:
        months.setdefault(month_of(day)[0], ([], [], []))[2].append((kind, item))
    if overall is None:
        overall = [(kind, item) for _, kind, item in details]
    return {
        "months": [
            {"month": first.strftime("%Y-%m"), **_compared(*months[first])}
            for first in sorted(months, reverse=True)
        ],
        "overall": _compared([v for _, v in rows], [r for _, r in trades], overall),
    }


def _row_out(row, found):
    if found.status in ("skipped", "unreadable"):
        return found.status
    if row.open:
        return "open"
    if row.net is None:
        return "withoutNet"
    if row.final_date is None:
        return "finalDateUnreadable" if row.final_unreadable else "withoutFinalDate"
    return None


def gather(plan, report_trades):
    """From the import's matching: rows, trades, details, overall details, left out."""
    left = dict.fromkeys(LEFT_OUT, 0)
    rows, details, overall, counted, out = [], [], [], {}, {}
    for record in plan.records:
        row, found = plan.rows[record.key], plan.found[record.key]
        why = _row_out(row, found)
        if why:
            left[why] += 1
            out[record.key] = why
            continue
        counted[record.key] = (row.final_date, cents(row.net))
        rows.append(counted[record.key])
        if found.status == "unmatched":
            item = {"number": row.number, "ticker": row.ticker, "net": money(cents(row.net))}
            details.append((row.final_date, "rowsWithoutTrade", item))
            overall.append(("rowsWithoutTrade", item))
    months = {month_of(day)[0] for day, _ in counted.values()}
    reasons = {t["tradeId"]: t["reasons"] for t in report_trades}
    matched = plan.matched()
    trades = []
    for trade_id, (trade_row, trade, result) in plan.evaluated.items():
        closed = result.result != "open"
        exited = trade_date(trade.closed_at) if closed else None
        named = {"tradeId": str(trade_id), "symbol": trade_row.symbol}
        items = matched.get(trade_id)
        if not items:
            if not closed:
                continue
            if month_of(exited)[0] not in months:
                left["appOutsidePeriod"] += 1
                continue
            trades.append((exited, result))
            item = named | {"app": money(result.net_cents)}
            details.append((exited, "tradesWithoutRow", item))
            overall.append(("tradesWithoutRow", item))
            continue
        if closed:
            trades.append((exited, result))
        mine = [counted[r.key] for r, _, _ in items if r.key in counted]
        whys = {WHY_OUT[out[r.key]] for r, _, _ in items if out.get(r.key) in WHY_OUT}
        if not closed:
            whys.discard(WHY_OUT["open"])  # open on both sides: nothing to compare yet
        whys = sorted(whys)
        theirs = sum((net for _, net in mine), ZERO)
        real, shifted = list(whys), []
        if not closed and mine:
            real.append("the trade is still open in the app")
        if closed and mine and not whys and theirs != result.net_cents:
            exact = sum((plan.rows[r.key].net for r, _, _ in items if r.key in counted), ZERO)
            if cents(exact) == result.net_cents:
                real += ["net differs", "the workbook rounds each row to the cent"]
            else:
                real += ["net differs"] + reasons.get(str(trade_id), [])
        touched = {month_of(day)[0]: day for day, _ in mine}
        if closed:
            touched[month_of(exited)[0]] = exited
            if any(month_of(day)[0] != month_of(exited)[0] for day, _ in mine):
                shifted.append("the workbook counts it in another month than the app")
        if len(mine) > 1 and closed and not real and not shifted:
            item = named | {"rows": len(mine)}
            details.append((exited, "merged", item))
            overall.append(("merged", item))
        if not real and not shifted:
            continue
        item = named | {
            "workbook": money(theirs) if mine else None,
            "app": money(result.net_cents) if closed else None,
            "difference": money(result.net_cents - theirs) if closed and mine else None,
            "reasons": real + shifted,
        }
        for day in touched.values():
            details.append((day, "tradesDiffer", item))
        if real:
            overall.append(("tradesDiffer", item))
    return rows, trades, details, overall, left
