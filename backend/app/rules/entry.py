"""Stops and entry discipline (RUL-P0-007 to 011, 014). These apply in both tiers.

`number` says which entry (0) or add of the trade is judged.
"""

from datetime import datetime, time, timedelta

from app.journal.grouping import EASTERN, trade_date
from app.journal.results import ZERO, effective_original
from app.rules.bans import banned_by
from app.rules.facts import (
    BREAK,
    CANNOT,
    NOT_CHECKED,
    OK,
    Check,
    cost_of,
    end_of,
    event_day,
    judge_percent,
)

RE_ENTRY_DAYS = 7
WAIT = timedelta(hours=24)  # D-023: from the plan to the first fill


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

    def away(price, before):
        return price < before if mine.trade.direction == "long" else price > before

    for number, tranche in enumerate(mine.trade.tranches):
        made = []
        for move in mine.moves(tranche):
            at, price, cause = move.effective_at, move.price, f"stop:{move.id}"
            before, why = _stop_before(mine, tranche, move, made), None
            if before is None:
                entries = facts.entered_by(tranche, end_of(at))
                before, why = mine.original(tranche, entries, move.history)
                if not why and away(price, before):
                    earlier = _original_before_merge(mine, tranche, move)
                    if earlier:
                        original, why = mine.usable(earlier, tranche, entries)
                        if not why and not away(price, original):
                            before = original
            status, missing = CANNOT, (why,)
            if not why and not facts.held(tranche, end_of(at))[0]:
                # most likely typed afterwards without its time; whether it counts is not known
                missing = ("the time of the stop move: no shares were held then",)
            elif not why:
                status, missing = BREAK if away(price, before) else OK, ()
            found.append(
                Check("stopMoved", status, at, before, price, missing, number, cause=cause)
            )
            # while two merged histories disagree, no stop among them is certain
            if tranche.key not in mine.disputed:
                made.append(move)
    return found


def _merges(stops):
    return {s.history: (s.merged_into, s.merged_at) for s in stops if s.history}


def _original_before_merge(mine, tranche, move):
    """The original until an entry with another one came in, if the move was made before that.

    A correction after such a merge chooses between the two, and was not yet there for this move.
    Where both were the same, a correction is an ordinary one and counts from the start.
    """
    stops = mine.stops[tranche.key]
    merges = _merges(stops)
    arrivals = [(_arrival(merges, history, move.history), history) for history in merges]
    for came, history in sorted((a for a in arrivals if a[0]), key=lambda a: a[0]):
        own = [s for s in stops if s.history == move.history and s.entered_at < came]
        mine_then = effective_original(own)
        theirs = effective_original([s for s in stops if s.history == history])
        if came > move.entered_at and mine_then and theirs and mine_then.price != theirs.price:
            return mine_then
    return None


def _stop_before(mine, tranche, move, made):
    """The last move before this one in the same history, or None if it is the first."""
    own = [m for m in made if m.history == move.history]
    if own:
        return own[-1].price
    # made after a merge, it follows what the merge brought, unless corrected since
    stops = mine.stops[tranche.key]
    merges = _merges(stops)
    corrected = [
        s.entered_at for s in stops if s.kind == "correction" and s.history == move.history
    ]
    brought = [
        m
        for m in made
        if (came := _arrival(merges, m.history, move.history)) and came < move.entered_at
        if not any(came < c < move.entered_at for c in corrected)
    ]
    return brought[-1].price if brought else None


def _arrival(merges, history, target):
    """When one history became part of another, perhaps over several merges; None if never.

    `target` is None for the entry as it is now, which every history has reached.
    """
    at = None
    while history in merges:
        history, at = merges[history]
        if history == target:
            return at
    return at if target is None else None


def banned(facts, mine, number):
    """The first fill inside a ban, under any name the ticker has had."""
    moments, names = facts.moments(mine.trade.tranches[number]), facts.names(mine)
    for moment in moments:
        if any(banned_by(facts.bans, name, moment.at) for name in names):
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
    losses = [
        facts.closed(t)
        for t in facts.closed_in(mine, mine.keys)
        if t is not mine and facts.closed(t) <= moment and t.net_before(event_day(moment)) < 0
    ]
    if not losses:
        return Check("reEntry", OK, moment.at, RE_ENTRY_DAYS)
    days = (event_day(moment) - event_day(max(losses))).days
    status = BREAK if days <= RE_ENTRY_DAYS else OK
    return Check("reEntry", status, moment.at, RE_ENTRY_DAYS, days)


def no_plan(facts, mine):
    """Before the plans start: a confirmed setup, or the user's "no plan" mark.

    From then on: a linked plan (PLAN-P0-009). The mark is a break either way.
    """
    at = facts.opened(mine).at
    if facts.plans_since is not None and at >= facts.plans_since:
        return Check("noPlan", OK if mine.plan and not mine.no_plan else BREAK, at)
    if mine.no_plan:
        return Check("noPlan", BREAK, at)
    if mine.has_setup:
        return Check("noPlan", OK, at)
    return Check("noPlan", CANNOT, at, missing=('a setup, or "no plan"',))


def plan_fail(facts, mine):
    """The plan in force at the first fill said FAIL (D-023)."""
    at = facts.opened(mine).at
    if mine.plan is None:
        return Check("planFail", NOT_CHECKED, at)
    return Check("planFail", BREAK if mine.plan.verdict == "FAIL" else OK, at)


def plan_too_soon(facts, mine):
    """`actual`: whole hours from the plan (an agent's: its upload) to the first fill."""
    at = facts.opened(mine).at
    if mine.plan is None:
        return Check("planTooSoon", NOT_CHECKED, at)
    waited = at - mine.plan.identified_at
    hours = int(WAIT.total_seconds() // 3600)
    actual = int(waited.total_seconds() // 3600)
    return Check("planTooSoon", BREAK if waited < WAIT else OK, at, hours, actual)
