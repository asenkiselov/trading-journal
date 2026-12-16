"""The one definition of every trade figure (spec 6 §8, principle 4; D9a-2 to D9a-5).

The trade list, the Statistics screen and the agents' tool all call this, so a figure means the
same everywhere. It takes the results of trades that are not voided, open ones included. Money is
summed in cents, as the journal shows it. A figure with nothing to divide by is None ("n/a").
"""

from decimal import Decimal

from app.journal.views import money, number

ZERO = Decimal(0)


def _mean(values):
    return sum(values, ZERO) / len(values) if values else None


def _estimated(result):
    return any(part.estimated for part in result.tranches)


def _r_group(group):
    scored = [t.r for t in group if t.r is not None]
    return {"average": number(_mean(scored), 4), "counted": len(scored), "of": len(group)}


def figures(results):
    closed = [t for t in results if t.result != "open"]
    wins = [t for t in closed if t.result == "win"]
    losses = [t for t in closed if t.result == "loss"]
    net = sum((t.net_cents for t in closed), ZERO)

    average_winner = _mean([t.net_cents for t in wins])
    average_loser = _mean([t.net_cents for t in losses])
    decided = len(wins) + len(losses)
    win_rate = Decimal(len(wins)) / decided if decided else None
    ratio = None
    if average_winner is not None and average_loser:
        ratio = average_winner / abs(average_loser)
    profitability = win_rate * ratio if win_rate is not None and ratio is not None else None

    unscored = [t for t in closed if t.r is None]
    review = sum(1 for t in unscored if t.needs_review)
    return {
        "counts": {
            "closed": len(closed),
            "open": len(results) - len(closed),
            "wins": len(wins),
            "losses": len(losses),
            "breakEven": len(closed) - decided,
        },
        "net": money(net),
        "winRate": number(win_rate, 4),
        "averageWinner": money(average_winner),
        "averageLoser": money(average_loser),
        "biggestWinner": money(max((t.net_cents for t in wins), default=None)),
        "biggestLoser": money(min((t.net_cents for t in losses), default=None)),
        "winLossRatio": number(ratio, 4),
        "holdDaysWinners": number(_mean([Decimal(t.hold_days) for t in wins]), 1),
        "holdDaysLosers": number(_mean([Decimal(t.hold_days) for t in losses]), 1),
        "expectancy": money(net / len(closed)) if closed else None,
        "profitability": number(profitability, 4),
        "r": {
            "all": _r_group(closed),
            "winners": _r_group(wins),
            "losers": _r_group(losses),
            # the journal scores R only for reviewed trades with no estimated stop (D-007)
            "leftOut": {
                "needsReview": review,
                "estimatedStop": sum(1 for t in unscored if not t.needs_review and _estimated(t)),
            },
        },
    }


def list_totals(results):
    """The trade list's four totals, from the same figures."""
    shown = figures(results)
    return {
        "closed": shown["counts"]["closed"],
        "net": shown["net"],
        "winRate": shown["winRate"],
        "winLossRatio": shown["winLossRatio"],
    }
