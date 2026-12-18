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
    # this day alone (CAP-P1-001): its change could not be placed exactly, or did not fit
    approximate_today: bool = False
    broken_today: bool = False
    growth: Decimal = ONE  # product of the daily factors up to here, skipping a broken day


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
        factor, today, broke = None, False, False
        if before is None:
            if not value and not flow:
                continue  # before any money arrived
            if flow > 0 and value <= flow * MORE_THAN_PUT_IN and not started_with_money:
                factor = value / flow
            else:
                today = held_before = True
        else:
            # money that moved on a day without a value cannot be placed exactly
            today = any(d < day for d, _ in moved)
            if before[1] > 0:
                factor = (value - flow) / before[1]
            elif flow > 0:
                factor = value / flow
            elif value or flow:
                today = True
        approximate = approximate or today
        if factor is not None:
            # an account cannot lose more than all it holds: something is on the wrong day
            if factor <= 0:
                broken, broke = broken or day, True
            else:
                growth *= factor
        before = (day, value)
        total = None if broken else growth - ONE
        points.append(
            Point(day, value, flow, total, approximate, held_before, broken, today, broke, growth)
        )
    return points


@dataclass
class Period:
    total: Decimal | None  # the period's time-weighted return; None, and `why`, when there is none
    first: date | None = None  # the first and last day with a value inside the period
    last: date | None = None
    base: date | None = None  # measured from this day's close; None: from the first deposit
    approximate: bool = False
    why: str | None = None


def between(points, start, end):
    """The return from the end of the day before `start` to the last value up to `end`
    (CAP-P1-001; D10db-5): the growth at the end over the growth the day before, less one.

    Flows in between change nothing, as each day's return leaves them out already. When the
    account's first day is inside, it starts from the first deposit, as the whole return does
    (or from the first value, when money was there before). Only the period's own days make it
    approximate, or leave it without a figure when they do not fit together.
    """
    inside = [p for p in points if start <= p.day <= end]
    if not inside:
        return Period(None, why="There is no account value in this period.")
    before = [p for p in points if p.day < start]
    base = before[-1].growth if before else ONE
    last = inside[-1]
    found = Period(
        None,
        first=inside[0].day,
        last=last.day,
        base=before[-1].day if before else None,
        approximate=any(p.approximate_today for p in inside),
    )
    if any(p.broken_today for p in inside):
        found.why = "The account's figures do not fit together over this period."
        return found
    found.total = last.growth / base - ONE
    return found
