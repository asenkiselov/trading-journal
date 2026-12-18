"""What may make up a difference from IBKR (CAP-P1-002; D10db-6). Pure, Decimal only.

The day it began is the first day of the latest unbroken run of days whose difference is over
1.00 USD; a day that cannot be compared ends the run. The items the app counts within a few days
of it are suggested, each as its effect on the app's balance (a cost is negative), closest to that
day's move first; within 1.00 USD of it is marked close. When the day before the run cannot be
compared, the move is not known and the items are set beside the difference itself.
Suggestions only: nothing is changed.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.journal.views import money
from app.ledger.history import TOLERANCE

WINDOW = 3  # days either side of the first day
MOST = 10


@dataclass(frozen=True)
class Candidate:
    day: date
    kind: str
    amount: Decimal  # its effect on the app's balance, in US dollars (a cost is negative)
    text: str
    close: bool = False


@dataclass(frozen=True)
class Explained:
    since: date
    change: Decimal | None  # how far the difference moved on that day; None when not known
    latest: Decimal
    summary: str
    suggestions: list


def _summary(since, change, latest):
    moved = "" if change is None else f"; that day it moved by {money(abs(change))}"
    if latest > 0:
        side = "above"
        likely = (
            "The app may count something IBKR does not (an item added by hand, an execution "
            "entered twice), or miss a cost (a commission, a fee, borrow)."
        )
    else:
        side = "below"
        likely = (
            "IBKR may have income the app does not (a dividend, interest, a deposit), "
            "or the app a cost IBKR does not."
        )
    return (
        f"Since {since.isoformat()} the app is {money(abs(latest))} USD {side} IBKR"
        f"{moved}. {likely}"
    )


def explain(days, candidates):
    """`days` [(day, difference or None)] in order; None when the latest is within 1.00 USD."""
    run = []
    for day, difference in reversed(days):
        if difference is None or abs(difference) <= TOLERANCE:
            break
        run.append((day, difference))
    if not run:
        return None
    since, first = run[-1]
    starts = len(days) == len(run)  # the account's first day: from nothing
    earlier = None if starts else days[len(days) - len(run) - 1][1]
    change = first if starts else None if earlier is None else first - earlier
    aim = run[0][1] if change is None else change
    near = [c for c in candidates if abs((c.day - since).days) <= WINDOW]
    off = lambda c: abs(c.amount - aim)  # noqa: E731
    ranked = sorted(near, key=lambda c: (off(c) > TOLERANCE, off(c), c.day))
    suggestions = [
        Candidate(c.day, c.kind, c.amount, c.text, off(c) <= TOLERANCE) for c in ranked[:MOST]
    ]
    latest = run[0][1]
    return Explained(since, change, latest, _summary(since, change, latest), suggestions)
