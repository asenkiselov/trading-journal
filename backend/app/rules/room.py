"""What the next new trade may still add without a break, right now (RUL-P1-001).

The figures and comparisons are those of the checks, so the two cannot disagree.
"""

from decimal import ROUND_FLOOR

from app.journal.results import CENT, ZERO
from app.rules import loss, size
from app.rules.facts import end_of, event_day


def rooms(facts, at):
    """One for each account in use."""
    return [room(facts, account, at) for account in _accounts(facts, at)]


def _accounts(facts, at):
    """Valued by the broker, with an open trade, or traded in this month."""
    month = event_day(end_of(at)).replace(day=1)
    used = {
        t.account for t in facts.trades if t.trade.is_open or event_day(facts.closed(t)) >= month
    }
    return sorted(used | set(facts.values))


def room(facts, account, at):
    """`state`: "blocked" if any new trade breaks a rule, "unknown" if that cannot be told,
    "no_limits" if there is nothing to check it against, else "room".
    """
    moment, limits = end_of(at), facts.limits.in_force(at)[0]
    today = event_day(moment)
    opened = facts.opened_that_day(account, moment)
    held = len(facts.open_in(account, moment))
    risk, missing = size.open_loss(facts, account, moment)
    items = [
        _count("newTradesPerDay", limits.new_trades_per_day, opened),
        _count("openPositions", limits.open_positions, held),
        _percent(
            "totalOpenRisk", limits.total_open_risk, risk, facts, account, today, missing, True
        ),
    ]
    for period, rule in loss.RULES.items():
        start, lost = loss.lost_in(facts, account, period, moment)
        limit = getattr(limits, f"loss_per_{period}")
        items.append(_percent(rule, limit, lost, facts, account, start))
    ahead = sorted(
        {
            t.trade.symbol
            for t in facts.trades
            if t.account == account and any(facts.moment(i).at > at for i in t.trade.fill_ids)
        }
    )
    for found in items:
        _not_certain(found, [f"an execution of {s} is dated later than now" for s in ahead])
    until = loss.pause_until(facts, account, moment)
    if until and until <= at:
        until = None
    # a new trade is also judged by its own size, which needs the account value
    missing = []
    if (limits.risk_per_trade is not None or limits.position_size is not None) and (
        facts.account_value(account, today) is None
    ):
        missing = [f"the account value before {today}"]
    # each new trade has a size, a stop and a sector: a limit of 0 on them allows no trade
    per_trade = {
        "riskPerTrade": limits.risk_per_trade,
        "positionSize": limits.position_size,
        "stopDistance": limits.stop_distance,
        "positionsPerSector": limits.positions_per_sector,
    }
    zero = [rule for rule, limit in per_trade.items() if limit is not None and limit == 0]
    if until or zero or any(i["full"] for i in items):
        state = "blocked"
    elif all(value is None for value in limits.model_dump().values()):
        state = "no_limits"
    elif missing or any(i["missing"] and i["limit"] is not None for i in items):
        state = "unknown"
    else:
        state = "room"
    return {
        "broker": account[0],
        "account": account[1],
        "state": state,
        "items": items,
        "missing": missing,
        "zero": zero,
        "pauseUntil": until,
    }


def _not_certain(found, reasons):
    """What is used up stays used up; any other figure is no longer known."""
    if not reasons or found["limit"] is None or found["full"]:
        return
    found.update(left=None, leftUsd=None, full=None)
    found["missing"] += reasons


def _item(rule, unit, limit, used, left=None, full=False, missing=(), usd=(None, None)):
    """`full`: any new trade breaks the rule; None if that is not known."""
    return {
        "rule": rule,
        "unit": unit,
        "limit": limit,
        "used": used,
        "left": left,
        "usedUsd": usd[0],
        "leftUsd": usd[1],
        "full": full,
        "missing": list(missing),
    }


def _count(rule, limit, used):
    if limit is None:
        return _item(rule, "count", None, used)
    return _item(rule, "count", limit, used, max(0, limit - used), used >= limit)


def _percent(rule, limit, part, facts, account, day, missing=(), any_risk=False):
    """`part` is the known part: more can only be added.

    `any_risk`: a limit of 0 leaves no room even with nothing used, as a new trade adds risk.
    A loss limit is reached only by a loss.
    """
    value = facts.account_value(account, day)
    known = value is not None and value > 0
    used = part * 100 / value if known else None
    if limit is None:
        # what is not known is said, also without a limit; the value is needed only for one
        return _item(rule, "percent", None, used, missing=missing, usd=(part, None))
    if not known:
        missing = (*missing, f"the account value before {day}")
        return _item(rule, "percent", limit, None, None, None, missing, (part, None))
    allowed = limit * value / 100
    full = part * 100 >= limit * value and (any_risk or part > 0)
    if missing and not full:
        return _item(rule, "percent", limit, used, None, None, missing, (part, None))
    # rounded down, so that the room shown is never more than there is
    left_usd = max(ZERO, allowed - part).quantize(CENT, ROUND_FLOOR)
    left = max(ZERO, limit - used)
    return _item(rule, "percent", limit, used, left, full, missing, (part, left_usd))
