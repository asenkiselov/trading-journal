"""How far it is to the normal tier (RUL-P1-003). The user switches the tier, never the app."""

from decimal import Decimal

from app.journal.grouping import trade_date
from app.journal.results import ZERO

GOAL_DAYS = 30
GOAL_TRADES = 20
GOAL_RESULT = 1
SYNC_GAP = 5  # days without a good sync after which days without a break are not certain


def days_without_break(saved_at, breaks, unknown, problems, today):
    """US Eastern days since the latest break that was not cleared, or since the first limits.

    `unknown`: (ticker, day) of checks that could not be done. `problems`: why the stored
    breaks may be out of date.
    """
    found = {"days": None, "goal": GOAL_DAYS, "since": None, "state": "not_met", "missing": []}
    if saved_at is None:
        return found | {"missing": ["no limits are saved yet"]}
    broken = [trade_date(b.happened_at) for b in breaks if not b.cleared_at and not b.retrospective]
    since = max([trade_date(saved_at), *broken])
    days = max(0, (today - since).days)
    # on the day itself a break would change nothing: the days since are the same
    tickers = sorted({symbol for symbol, day in unknown if day > since})
    missing = list(problems)
    missing += [f"{symbol} could not be fully checked" for symbol in tickers]
    state = "not_met" if days < GOAL_DAYS else "uncertain" if missing else "met"
    return found | {"days": days, "since": since, "state": state, "missing": missing}


def results(facts):
    """Win rate x win/loss ratio over the last closed trades of all accounts (spec 6)."""
    closed = sorted((t for t in facts.trades if not t.trade.is_open), key=facts.closed)
    nets = [
        t.before_borrow - sum((amount for _, amount in t.borrow), ZERO)
        for t in closed[-GOAL_TRADES:]
    ]
    wins, losses = [n for n in nets if n > 0], [-n for n in nets if n < 0]
    won, lost, decided = sum(wins, ZERO), sum(losses, ZERO), len(wins) + len(losses)
    missing = []
    ratio = result = None
    if decided and not wins:
        ratio = result = ZERO
    elif decided and losses:
        ratio = (won / len(wins)) / (lost / len(losses))
        # in one division, as the steps before it would each be rounded
        result = won * len(losses) / (decided * lost)
    elif len(nets) == GOAL_TRADES:
        missing = ["no losing trade to compare with"]
    if len(nets) < GOAL_TRADES:
        state = "not_met"
    elif result is None:
        state = "uncertain"
    else:
        # multiplied out, so that nothing is rounded before it is compared
        state = "met" if won * len(losses) > GOAL_RESULT * decided * lost else "not_met"
    return {
        "trades": len(nets),
        "goalTrades": GOAL_TRADES,
        "winRate": Decimal(len(wins)) / decided if decided else None,
        "ratio": ratio,
        "result": result,
        "goal": GOAL_RESULT,
        "state": state,
        "missing": missing,
    }
