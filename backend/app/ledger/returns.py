"""Time-weighted return: each day's change without the money put in or taken out (CAP-P0-009).

Money is taken to arrive at the end of its day. Pure.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

ZERO, ONE = Decimal(0), Decimal(1)
# a first value this far above the first deposit means money was there already
MORE_THAN_PUT_IN = Decimal("1.5")


@dataclass
class Point:
    day: date
    value: Decimal
    flow: Decimal  # put in less taken out since the day before
    total: Decimal | None  # return from the start up to this day
    approximate: bool  # from here back, some change could not be placed on its day
    held_before: bool = False  # the account held money before the first day
    broken: date | None = None  # the day the figures stopped fitting together


def returns(values, flows, started_with_money=False):
    """`values` are (day, account value), `flows` (day, amount put in).

    `started_with_money` says the first value holds more than the deposits can explain.
    """
    points, before, growth = [], None, ONE
    approximate, held_before, broken = False, False, None
    for day, value in sorted(values):
        since = before[0] if before else None
        moved = [(d, a) for d, a in flows if (since is None or d > since) and d <= day]
        flow = sum((a for _, a in moved), ZERO)
        factor = None
        if before is None:
            if not value and not flow:
                continue  # before any money arrived
            if flow > 0 and value <= flow * MORE_THAN_PUT_IN and not started_with_money:
                factor = value / flow
            else:
                approximate = held_before = True
        else:
            # money that moved on a day without a value cannot be placed exactly
            approximate = approximate or any(d < day for d, _ in moved)
            if before[1] > 0:
                factor = (value - flow) / before[1]
            elif flow > 0:
                factor = value / flow
            elif value or flow:
                approximate = True
        if factor is not None:
            # an account cannot lose more than all it holds: something is on the wrong day
            if factor <= 0:
                broken = broken or day
            else:
                growth *= factor
        before = (day, value)
        total = None if broken else growth - ONE
        points.append(Point(day, value, flow, total, approximate, held_before, broken))
    return points
