"""Risk, size and counts at an entry, an add or a stop move (RUL-P0-001 to 006).

Each check looks at the journal as it was at `moment`, that fill included.
"""

from app.journal.results import ZERO
from app.rules.bans import ticker_key
from app.rules.facts import cost_of, event_day, judge_count, judge_percent


def risk(facts, mine, moment, limits):
    """What all entries so far lose at their original stops, exits or not (P0-001)."""
    total, missing = ZERO, []
    for tranche in mine.trade.tranches:
        entries = facts.entered_by(tranche, moment)
        if not entries:
            continue
        stop, why = mine.original(tranche, entries)
        if why:
            missing.append(why)
        else:
            shares = sum((e.quantity for e in entries), ZERO)
            total += max(ZERO, mine.loss(shares, cost_of(entries), stop))
    value = facts.account_value(mine.account, event_day(moment))
    return judge_percent("riskPerTrade", moment.at, limits.risk_per_trade, total, value, missing)


def position_size(facts, mine, moment, limits):
    """What the open shares cost (P0-002)."""
    cost = sum((facts.held(t, moment)[1] for t in mine.trade.tranches), ZERO)
    value = facts.account_value(mine.account, event_day(moment))
    return judge_percent("positionSize", moment.at, limits.position_size, cost, value)


def open_positions(facts, mine, moment, limits):
    count = len(facts.open_in(mine.account, moment))
    return judge_count("openPositions", moment, limits.open_positions, count)


def sector(facts, mine, moment, limits):
    def sector_of(trade):
        names = [facts.sectors.get(ticker_key(symbol)) for symbol in trade.symbols]
        return next((name.casefold() for name in names if name), None)

    limit, wanted = limits.positions_per_sector, sector_of(mine)
    others = [t for t in facts.open_in(mine.account, moment) if t is not mine]
    if not wanted:
        missing = [f"the sector of {mine.trade.symbol}"]
        return judge_count("positionsPerSector", moment, limit, 0, missing=missing)
    unknown = sorted({t.trade.symbol for t in others if not sector_of(t)})
    count = 1 + sum(1 for t in others if sector_of(t) == wanted)
    at_most = count + sum(1 for t in others if not sector_of(t))
    missing = [f"the sector of {symbol}" for symbol in unknown]
    return judge_count("positionsPerSector", moment, limit, count, at_most, missing)


def open_loss(facts, account, moment):
    """(what is certainly at risk, why the rest is not known) in the account at that moment."""
    total, missing = ZERO, []
    for other in facts.open_in(account, moment):
        lost, unknown = ZERO, []
        for tranche in other.trade.tranches:
            shares, cost = facts.held(tranche, moment)
            if not shares:
                continue
            stop, why = other.stop_at(tranche, moment.at, facts.entered_by(tranche, moment))
            if why:
                unknown.append(why)
            else:
                lost += other.loss(shares, cost, stop)
        # an unknown part could be a locked-in gain, so such a trade adds nothing that is certain
        if unknown:
            missing += unknown
        else:
            total += max(ZERO, lost)
    return total, missing


def open_risk(facts, mine, moment, limits):
    """What every open trade loses from its average entry to its stops, gains left out (P0-005)."""
    total, missing = open_loss(facts, mine.account, moment)
    value = facts.account_value(mine.account, event_day(moment))
    return judge_percent("totalOpenRisk", moment.at, limits.total_open_risk, total, value, missing)


def new_trades(facts, mine, moment, limits):
    """Trades opened that US Eastern day up to this one, whether still open or not (P0-006)."""
    count = facts.opened_that_day(mine.account, moment)
    return judge_count("newTradesPerDay", moment, limits.new_trades_per_day, count)
