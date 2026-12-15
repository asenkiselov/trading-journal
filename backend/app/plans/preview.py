"""Which limits a plan would break if it were entered now (PLAN-P0-005).

The same judges as the checks, and the room of today, so the three cannot disagree.
"""

from app.journal.results import ZERO
from app.rules import room, size
from app.rules.bans import banned_by, ticker_key
from app.rules.evaluate import figure
from app.rules.facts import (
    BREAK,
    CANNOT,
    NOT_CHECKED,
    OK,
    Check,
    end_of,
    event_day,
    judge_count,
    judge_percent,
)

LOSS_RULES = ("lossPerDay", "lossPerWeek", "lossPerMonth")


def preview(facts, account, symbol, entry, stop, sizing, at):
    moment, limits = end_of(at), facts.limits.in_force(at)[0]
    value = facts.account_value(account, event_day(moment))
    found = [
        judge_percent(
            "riskPerTrade", at, limits.risk_per_trade, sizing.risk or ZERO, _whole(value, sizing)
        ),
        judge_percent(
            "positionSize", at, limits.position_size, sizing.position or ZERO, _whole(value, sizing)
        ),
        judge_percent("stopDistance", at, limits.stop_distance, abs(entry - stop), entry),
    ]
    ban = banned_by(facts.bans, symbol, at)
    found.append(Check("bannedTicker", BREAK if ban else OK, at))
    held = facts.open_in(account, moment)
    found.append(judge_count("openPositions", moment, limits.open_positions, len(held) + 1))
    opened = facts.opened_that_day(account, moment)
    found.append(judge_count("newTradesPerDay", moment, limits.new_trades_per_day, opened + 1))
    found.append(_sector(facts, held, symbol, moment, limits.positions_per_sector))
    risk, missing = size.open_loss(facts, account, moment)
    if sizing.risk is None:
        missing = [*missing, "the size of the plan"]
    found.append(
        judge_percent(
            "totalOpenRisk", at, limits.total_open_risk, risk + (sizing.risk or ZERO), value,
            missing,
        )
    )  # fmt: skip
    today = room.room(facts, account, at)
    for item in today["items"]:
        if item["rule"] in LOSS_RULES:
            found.append(_from_room(item, at))
    paused = today["pauseUntil"]
    found.append(Check("pauseAfterLosses", BREAK if paused else OK, at))
    return [_view(check) for check in found], ban


def _whole(value, sizing):
    # without a size the plan's own share of the account cannot be judged
    return value if sizing.shares is not None else None


def _sector(facts, held, symbol, moment, limit):
    def sector_of(trade):
        names = [facts.sectors.get(ticker_key(s)) for s in trade.symbols]
        return next((name.casefold() for name in names if name), None)

    wanted = facts.sectors.get(ticker_key(symbol))
    if not wanted:
        return judge_count(
            "positionsPerSector", moment, limit, 0, missing=[f"the sector of {symbol}"]
        )
    wanted = wanted.casefold()
    unknown = sorted({t.trade.symbol for t in held if not sector_of(t)})
    count = 1 + sum(1 for t in held if sector_of(t) == wanted)
    at_most = count + len([t for t in held if not sector_of(t)])
    missing = [f"the sector of {s}" for s in unknown]
    return judge_count("positionsPerSector", moment, limit, count, at_most, missing)


def _from_room(item, at):
    if item["limit"] is None:
        return Check(item["rule"], NOT_CHECKED, at)
    status = BREAK if item["full"] else CANNOT if item["full"] is None else OK
    return Check(item["rule"], status, at, item["limit"], item["used"], tuple(item["missing"]))


def _view(check):
    return {
        "rule": check.rule,
        "status": check.status,
        "limit": None if check.limit is None else figure(check.limit),
        "actual": None if check.actual is None else figure(check.actual),
        "missing": list(check.missing),
    }
