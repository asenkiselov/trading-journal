"""RUL-P1-003: the two goals on the way to the normal tier. All figures are made up."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.rules import progress
from app.rules.progress import days_without_break, results
from tests.rules.factories import START, D, facts, fill
from tests.rules.test_loss import round_trip

SAVED = datetime(2024, 1, 2, 15, tzinfo=UTC)
TODAY = date(2024, 3, 4)


def broken(day, retrospective=False, cleared=False, reason=None):
    return SimpleNamespace(
        happened_at=datetime.combine(day, datetime.min.time(), UTC) + timedelta(hours=15),
        retrospective=retrospective,
        cleared_at=SAVED if cleared else None,
        reason=reason,
    )


def days(breaks=(), saved=SAVED, unknown=(), problem=None, today=TODAY):
    return days_without_break(saved, breaks, unknown, [problem] if problem else [], today)


@pytest.mark.parametrize("ago, state", [(0, "not_met"), (29, "not_met"), (30, "met"), (31, "met")])
def test_thirty_days(ago, state):
    found = days([broken(TODAY - timedelta(days=ago)), broken(TODAY - timedelta(days=50))])
    assert (found["days"], found["goal"], found["state"]) == (ago, 30, state)
    assert found["since"] == TODAY - timedelta(days=ago)


def test_which_breaks_count():
    recent = TODAY - timedelta(days=3)
    assert days([broken(recent, reason="why")])["days"] == 3
    for other in (broken(recent, retrospective=True), broken(recent, cleared=True)):
        assert days([other])["days"] == 62  # since the limits were first saved


def test_never_before_the_first_limits():
    found = days(saved=datetime(2024, 3, 1, 3, tzinfo=UTC))  # still February in New York
    assert (found["days"], found["since"]) == (4, date(2024, 2, 29))
    none = days(saved=None)
    assert (none["days"], none["since"], none["state"]) == (None, None, "not_met")


def test_what_could_not_be_checked_is_not_a_pass():
    late = [("AAA", TODAY - timedelta(days=10))]
    found = days(unknown=late)
    assert (found["days"], found["state"]) == (62, "uncertain")
    assert "AAA" in found["missing"][0]
    # it happened before the latest break, so it says nothing about the days since
    last = TODAY - timedelta(days=31)
    assert days([broken(last)], unknown=[("AAA", last - timedelta(days=1))])["state"] == "met"
    # the same day: whether it is a break or not, the days since are the same
    assert days([broken(last)], unknown=[("AAA", last)])["state"] == "met"
    assert days([broken(TODAY)], unknown=late)["state"] == "not_met"
    assert days(problem="the last check failed")["state"] == "uncertain"


def closed(*amounts, step=0.5):
    return [f for n, a in enumerate(amounts) for f in round_trip(a, n * step, f"T{n}", hours=1)]


def test_the_formula_of_the_statistics():
    found = results(facts(closed(*[30, 10, -10, -10, 0] * 4)))
    # 8 wins of 16, 20 on average; 8 losses, 10 on average; the break-even ones are in neither
    assert (found["trades"], found["winRate"], found["ratio"]) == (20, D("0.5"), 2)
    assert (found["result"], found["state"]) == (1, "not_met")  # 1.0 itself is not above 1.0


def test_just_above_one_is_met():
    found = results(facts(closed(*[20, -10] * 9, "20.01", -10)))
    assert found["result"] > 1 and found["state"] == "met"


def test_fewer_than_twenty_is_not_enough():
    found = results(facts(closed(*[50, -10] * 9, 50)))
    assert (found["trades"], found["goalTrades"], found["state"]) == (19, 20, "not_met")
    assert found["result"] > 1


def test_only_the_last_twenty_by_closing_time():
    long_held = [fill("buy", 1, 500, 0, symbol="OLD"), fill("sell", 1, 900, 1, symbol="OLD")]
    later = [f for n in range(20) for f in round_trip(10 if n % 2 else -10, 2 + n, f"T{n}")]
    found = results(facts([*later, *long_held, fill("buy", 1, 10, 30, symbol="OPEN")]))
    assert (found["trades"], found["ratio"]) == (20, 1)
    held_longer = [long_held[0], fill("sell", 1, 900, 25, symbol="OLD")]
    assert results(facts([*later, *held_longer]))["ratio"] > 1


def test_all_accounts_count_together():
    other = [fill(f.side, 1, f.price, 20, symbol="Z", account="A2") for f in round_trip(5, 1, "Z")]
    assert results(facts([*closed(10, -10), *other]))["trades"] == 3


def test_borrow_fees_and_commissions_are_part_of_the_result():
    fills = closed(*[20, -10] * 10)
    assert results(facts(fills))["result"] == 1
    fee = ("T0", date(2024, 3, 4), "15")
    assert results(facts(fills, trade_fees=[fee]))["result"] < 1


def test_nothing_to_divide_by():
    none = results(facts([]))
    assert (none["trades"], none["winRate"], none["ratio"], none["result"]) == (0, None, None, None)
    assert none["state"] == "not_met"
    winners = results(facts(closed(*[10] * 20)))
    assert (winners["winRate"], winners["ratio"], winners["result"]) == (1, None, None)
    assert winners["state"] == "uncertain" and "losing" in winners["missing"][0]
    losers = results(facts(closed(*[-10] * 20)))
    assert (losers["winRate"], losers["result"], losers["state"]) == (0, 0, "not_met")


def test_goals():
    assert (progress.GOAL_DAYS, progress.GOAL_TRADES, progress.GOAL_RESULT) == (30, 20, 1)
    assert START.date() == TODAY
