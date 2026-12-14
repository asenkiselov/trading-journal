"""The workbook against the app, and why they differ (SYNC-P0-017)."""

from decimal import ROUND_HALF_UP, Decimal

from app.journal.grouping import trade_date
from app.journal.views import money, number

TOLERANCE = Decimal(1)
CENT = Decimal("0.01")
ZERO = Decimal(0)


def _total(values):
    return sum(values, ZERO).quantize(CENT, ROUND_HALF_UP)


def _weighted(pairs):
    shares = sum((s for s, _ in pairs), ZERO)
    return sum((s * price for s, price in pairs), ZERO) / shares if shares else None


def _plain(value):
    return number(value.quantize(Decimal("0.0001"), ROUND_HALF_UP).normalize())


def _reasons(plan, trade_id, rows, difference):
    """Names only what was compared. Amounts are the app's minus the workbook's."""
    if abs(difference) <= TOLERANCE:
        return []
    _, trade, result = plan.evaluated[trade_id]
    index = plan.journal.by_opening[trade.opening_fill_id, trade.opening_part]
    borrow = _total(plan.journal.borrow.get((index, t.key), ZERO) for t in trade.tranches)
    reasons = []
    for name, amount in (
        ("commission", result.fees - borrow - _total(r.commission for r in rows)),
        ("borrow fee", borrow - _total(r.borrow for r in rows)),
    ):
        if abs(amount) > TOLERANCE:
            reasons.append(f"{name} differs by {money(amount)}")
    gross = result.gross - _total(r.net + r.commission + r.borrow for r in rows)
    held = sum((t.quantity for t in trade.tranches), ZERO)
    theirs = sum((r.shares for r in rows), ZERO)
    still_open = trade.is_open or any(r.open for r in rows)
    if abs(gross) > TOLERANCE:
        sign = 1 if trade.direction == "long" else -1
        entered = _weighted([(r.shares, r.entry_price) for r in rows])
        left = [(r.shares, r.exit_price) for r in rows if r.exit_price is not None]
        out = _weighted(left) if len(left) == len(rows) else None
        # how much of the difference each price accounts for
        by_entry = (entered - result.avg_entry) * held * sign
        by_exit = (result.avg_exit - out) * held * sign if out and result.avg_exit else ZERO
        same_size = theirs == held
        if not same_size:
            reasons.append(f"shares differ: app {number(held)}, workbook {number(theirs)}")
        if same_size and abs(entered - result.avg_entry) * held > TOLERANCE:
            reasons.append(
                f"entry price differs: app {_plain(result.avg_entry)}, workbook {_plain(entered)}"
            )
            gross_left = gross - by_entry
        else:
            gross_left = gross
        if same_size and abs(by_exit) > TOLERANCE:
            reasons.append(
                f"exit price differs: app {_plain(result.avg_exit)}, workbook {_plain(out)}"
            )
            gross_left -= by_exit
        if not same_size or still_open:
            reasons.append(f"the result before costs differs by {money(gross)}")
        elif abs(gross_left) > TOLERANCE:
            reasons.append(f"unexplained: the result before costs differs by {money(gross_left)}")
    if still_open:
        reasons.append("still open")
    if len(rows) > 1:
        reasons.append(f"{len(rows)} rows are one trade")
    if all(r.endswith("one trade") for r in reasons):
        reasons.append("unexplained")
    return reasons


def build(plan):
    trades, workbook, app = [], ZERO, ZERO
    for trade_id, items in plan.matched().items():
        row, trade, result = plan.evaluated[trade_id]
        rows = [r for _, r, _ in items]
        ours, theirs, difference = result.net_cents, None, None
        if all(r.net is not None for r in rows):
            theirs = _total(r.net for r in rows)
            difference = ours - theirs
            workbook += theirs
            app += ours
        trades.append(
            {
                "tradeId": str(trade_id),
                "symbol": row.symbol,
                "entryDate": trade_date(trade.opened_at).isoformat(),
                "rows": [r.number for r in rows],
                "workbook": None if theirs is None else money(theirs),
                "app": money(ours),
                "difference": None if difference is None else money(difference),
                "reasons": ["the workbook has no net result"]
                if theirs is None
                else _reasons(plan, trade_id, rows, difference),
            }
        )
    counts = dict.fromkeys(("matched", "skipped", "unmatched", "unreadable"), 0)
    for found in plan.found.values():
        counts[found.status] += 1
    considered = len(plan.found) - counts["skipped"]
    auto = sum(f.how == "auto" for f in plan.found.values())
    used = {ref for f in plan.found.values() for ref in f.entries}
    synced = [
        fill.executed_at
        for key, fill in plan.journal.fills.items()
        if not fill.voided and plan.journal.records[key].source == "synced"
    ]
    return {
        "trades": sorted(trades, key=lambda t: (t["entryDate"], t["symbol"])),
        "counts": counts,
        "withoutNet": sum(t["workbook"] is None for t in trades),
        "rowsWithoutStop": sorted(
            r.number for r in plan.rows.values() if r.stop is None and not r.problem
        ),
        "matchedAutomatically": number(Decimal(auto) / considered, 4) if considered else None,
        "workbookNet": money(workbook),
        "appNet": money(app),
        "withoutRow": sorted(
            (
                {"ref": ref, "symbol": e.symbol, "date": e.day.isoformat()}
                for ref, (e, *_) in plan.entries.items()
                if ref not in used
            ),
            key=lambda x: (x["date"], x["symbol"]),
        ),
        "historyFrom": trade_date(min(synced)).isoformat() if synced else None,
    }
