"""Stops and entry discipline (RUL-P0-007 to 011, 014). These apply in both tiers.

`number` says which entry (0) or add of the trade is judged.
"""

from datetime import datetime, time, timedelta

from app.journal.grouping import EASTERN, trade_date
from app.journal.results import ZERO
from app.rules.bans import banned_by, ticker_key
from app.rules.facts import (
    BREAK,
    CANNOT,
    OK,
    Check,
    cost_of,
    end_of,
    event_day,
    judge_percent,
)

RE_ENTRY_DAYS = 7


def no_stop(facts, mine, number):
    tranche = mine.trade.tranches[number]
    at = facts.moments(tranche)[0].at
    given = [s for s in mine.stops[tranche.key] if s.kind != "move"]
    _, why = mine.original(tranche)
    if given and why:
        return Check("noStop", CANNOT, at, missing=(why,), tranche=number)
    if given:
        late = trade_date(given[0].entered_at) > trade_date(at)
        return Check("noStop", OK, at, tranche=number, entered_late=late)
    # the trader gets the rest of the day, and a sync to see the trade, before it counts
    day_over = datetime.combine(trade_date(at) + timedelta(days=1), time(), EASTERN)
    if facts.synced_at and facts.synced_at >= day_over:
        return Check("noStop", BREAK, at, tranche=number)
    missing = (f"{why}; it counts as missing after the day has ended and a sync has run",)
    return Check("noStop", CANNOT, at, missing=missing, tranche=number)


def stop_distance(facts, mine, number, moment, limits):
    """From the average price of this entry to its original stop, in percent of that price."""
    tranche = mine.trade.tranches[number]
    entries = facts.entered_by(tranche, moment)
    shares, cost = sum((e.quantity for e in entries), ZERO), cost_of(entries)
    stop, why = mine.original(tranche, entries)
    lost = ZERO if why else mine.loss(shares, cost, stop)
    missing = (why,) if why else ()
    limit = limits.stop_distance
    return judge_percent("stopDistance", moment.at, limit, lost, cost, missing)


def stop_moves(facts, mine):
    """One result for each move: `limit` is the stop before it, `actual` the new one."""
    found = []
    for number, tranche in enumerate(mine.trade.tranches):
        before = None
        for move in mine.moves(tranche):
            at, price = move.effective_at, move.price
            why = None
            if before is None:
                before, why = mine.original(tranche, facts.entered_by(tranche, end_of(at)))
            if not why and not facts.held(tranche, end_of(at))[0]:
                # most likely typed afterwards without its time; whether it counts is not known
                missing = ("the time of the stop move: no shares were held then",)
                check = Check("stopMoved", CANNOT, at, before, price, missing, number)
            elif why:
                check = Check("stopMoved", CANNOT, at, None, price, (why,), number)
            else:
                worse = price < before if mine.trade.direction == "long" else price > before
                status = BREAK if worse else OK
                check = Check("stopMoved", status, at, before, price, tranche=number)
            found.append(check)
            # after two histories were merged, no stop among them is certain
            if tranche.key not in mine.disputed:
                before = price
    return found


def banned(facts, mine, number):
    """The first fill inside a ban, under the ticker's name of today or an earlier one."""
    moments = facts.moments(mine.trade.tranches[number])
    for moment in moments:
        if any(banned_by(facts.bans, symbol, moment.at) for symbol in mine.symbols):
            return Check("bannedTicker", BREAK, moment.at, tranche=number)
    return Check("bannedTicker", OK, moments[0].at, tranche=number)


def add_to_loser(facts, mine, number):
    """`limit` is the average entry of the shares held just before, `actual` the add's price.

    Judged for each day the order filled, by that day's average price; the first bad day stands.
    """
    tranche = mine.trade.tranches[number]
    days = {}
    for e in sorted(tranche.entries, key=lambda e: facts.moment(e.fill_id)):
        days.setdefault(event_day(facts.moment(e.fill_id)), []).append(e)
    for entries in days.values():
        first = facts.moment(entries[0].fill_id)
        held = [facts.held(t, first) for t in mine.trade.tranches]
        # that first fill is counted in what is held by then, but was not held before it
        shares = sum((s for s, _ in held), ZERO) - entries[0].quantity
        cost = sum((c for _, c in held), ZERO) - cost_of(entries[:1])
        added, quantity = cost_of(entries), sum((e.quantity for e in entries), ZERO)
        # compared multiplied out, so that nothing is rounded
        difference = added * shares - cost * quantity
        worse = difference < 0 if mine.trade.direction == "long" else difference > 0
        status = BREAK if worse else OK
        average, price = cost / shares, added / quantity
        result = Check("addToLoser", status, first.at, average, price, tranche=number)
        if worse:
            break
    return result


def re_entry(facts, mine):
    """Days since the last losing close of the same ticker; the 7th day is still too early."""
    moment = facts.opened(mine)
    tickers = {ticker_key(symbol) for symbol in mine.symbols}
    losses = [
        facts.closed(t)
        for t in facts.same_account(mine)
        if t is not mine and not t.trade.is_open and t.net_before(event_day(moment)) < 0
        if tickers & {ticker_key(symbol) for symbol in t.symbols} and facts.closed(t) <= moment
    ]
    if not losses:
        return Check("reEntry", OK, moment.at, RE_ENTRY_DAYS)
    days = (event_day(moment) - event_day(max(losses))).days
    status = BREAK if days <= RE_ENTRY_DAYS else OK
    return Check("reEntry", status, moment.at, RE_ENTRY_DAYS, days)


def no_plan(facts, mine):
    at = facts.opened(mine).at
    if mine.no_plan:
        return Check("noPlan", BREAK, at)
    if mine.has_setup:
        return Check("noPlan", OK, at)
    return Check("noPlan", CANNOT, at, missing=('a setup, or "no plan"',))
