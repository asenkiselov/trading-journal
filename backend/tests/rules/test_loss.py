"""RUL-P0-012 and 013: loss limits and the pause after losses. All figures are made up."""

from datetime import datetime, timedelta

import pytest

from app.journal.grouping import EASTERN
from app.rules import loss
from tests.rules.factories import ACCOUNT, MONDAY, D, facts, fill, tier, trade_of

LIMITS = tier(loss_per_day="0.3", loss_per_week="0.7", loss_per_month="1.3")


def round_trip(result, at, symbol, hours=0.5):
    """A trade of one share, closed at `at` days after START with that result."""
    return [
        fill("buy", 1, 500, at - hours / 24, symbol=symbol),
        fill("sell", 1, 500 + D(result), at, symbol=symbol),
    ]


def check(found, period="day", symbol="NEW", limits=LIMITS):
    return loss.loss_limit(found, trade_of(found, symbol), period, limits)


def new(at):
    return fill("buy", 1, 10, at, symbol="NEW", commission="5")


@pytest.mark.parametrize("result, status", [("-29.99", "ok"), ("-30", "break"), ("-31", "break")])
def test_a_loss_limit_is_reached_at_equality(result, status):
    found = facts([*round_trip(result, 0.1, "A"), new(0.2)])
    checked = check(found)
    assert (checked.rule, checked.status, checked.limit) == ("lossPerDay", status, D("0.3"))
    assert checked.actual == -D(result) / 100


def test_a_later_gain_counts_and_what_comes_after_the_entry_does_not():
    fills = [*round_trip(-40, 0.05, "A"), *round_trip(20, 0.1, "B"), new(0.15)]
    assert check(facts(fills)).actual == D("0.2")
    assert check(facts([*fills, *round_trip(-90, 0.2, "C")])).actual == D("0.2")
    # more gains than losses: no loss at all
    assert check(facts([*round_trip(40, 0.1, "A"), new(0.15)])).actual == 0


def test_each_period_starts_anew():
    # START is Monday, 4 March 2024
    found = facts([
        *round_trip(-40, -4, "A"),  # Thursday, 29 February
        *round_trip(-50, -3, "B"),  # Friday, 1 March
        *round_trip(-60, 1, "C"),  # Tuesday
        *round_trip(-25, 2, "D"),  # Wednesday
        new(2.1),
    ])  # fmt: skip
    results = {p: check(found, p).actual for p in ("day", "week", "month")}
    assert results == {"day": D("0.25"), "week": D("0.85"), "month": D("1.35")}


def test_sunday_belongs_to_the_week_before():
    found = facts([*round_trip(-80, 6, "A"), new(7)])  # Sunday, then Monday
    assert check(found, "week").actual == 0


def test_fees_and_borrow_are_part_of_the_result():
    fills = [
        fill("sell", 1, 500, 0, symbol="A", commission="2"),
        fill("buy", 1, 510, 1, symbol="A", commission="3"),
        new(1.1),
    ]
    fees = {ACCOUNT: [(MONDAY, D(4)), (MONDAY + timedelta(days=1), D(100))]}
    found = facts(fills, borrow=fees)
    # that day: 10 lost and 3 paid; the day's own borrow fee is charged after it ends
    assert check(found, "day").actual == D("0.13")
    assert check(found, "week").actual == D("0.19")


def test_a_loser_turned_around_by_one_fill_counts_but_not_the_new_trades_own_fee():
    found = facts([
        fill("buy", 1, 500, symbol="NEW"),
        fill("sell", 2, 460, 0.1, symbol="NEW", commission="2"),
    ])  # fmt: skip
    result = check(found)
    assert (result.status, result.actual) == ("break", D("0.41"))


def test_the_value_is_of_the_start_of_the_period():
    day = lambda n: MONDAY + timedelta(days=n)  # noqa: E731
    values = {ACCOUNT: {day(-1): D(10000), day(1): D(1000)}}
    found = facts([*round_trip(-40, 2, "A"), new(2.1)], values=values)
    assert check(found, "day").actual == 4
    assert check(found, "week").actual == D("0.4")
    result = check(found, "month")  # 1 March is too long before any value
    assert result.status == "cannot_evaluate" and result.missing


def test_losses_of_another_account_do_not_count():
    other = [fill("buy", 1, 500, symbol="A", account="B2")]
    other.append(fill("sell", 1, 400, 0.1, symbol="A", account="B2"))
    assert check(facts([*other, new(0.2)])).actual == 0


def test_no_limit_is_not_checked():
    assert check(facts([new(0)]), limits=tier()).status == "not_checked"


# the pause (P0-013)


def pause(*fills):
    found = facts([f for group in fills for f in group])
    return loss.pause(found, trade_of(found, "NEW"))


def test_a_new_trade_within_24_hours_after_two_straight_losses():
    two = round_trip(-1, 0, "A"), round_trip(-1, 0.5, "B")
    assert pause(*two, [new(0.6)]).status == "break"
    assert pause(*two, [new(1.49)]).status == "break"
    assert pause(*two, [new(1.5)]).status == "ok"
    assert pause(two[0], [new(0.1)]).status == "ok"
    assert pause([new(0.1)]).status == "ok"


@pytest.mark.parametrize("between", [5, 0])
def test_a_win_or_break_even_resets(between):
    trades = round_trip(-1, 0, "A"), round_trip(between, 0.2, "B"), round_trip(-1, 0.4, "C")
    assert pause(*trades, [new(0.5)]).status == "ok"
    assert pause(*trades, round_trip(-1, 0.45, "D"), [new(0.5)]).status == "break"


def test_a_third_loss_starts_the_pause_again():
    trades = [round_trip(-1, n, s) for n, s in ((0, "A"), (0.5, "B"), (1.2, "C"))]
    assert pause(*trades, [new(1.9)]).status == "break"


def test_a_close_after_the_entry_does_not_count():
    assert pause(round_trip(-1, 0, "A"), [new(0.1)], round_trip(-1, 0.2, "B")).status == "ok"


def test_a_borrow_fee_charged_after_the_entry_does_not_start_a_pause():
    fills = [
        *round_trip(-1, 0, "A"),
        fill("sell", 1, 50, 0.1, symbol="B"),
        fill("buy", 1, "49.9", 0.2, symbol="B"),
        new(0.3),
    ]
    found = facts(fills, trade_fees=[("B", MONDAY + timedelta(days=1), "1")])
    assert loss.pause(found, trade_of(found, "NEW")).status == "ok"
    found = facts(fills, trade_fees=[("B", MONDAY - timedelta(days=1), "1")])
    assert loss.pause(found, trade_of(found, "NEW")).status == "break"


def test_24_hours_are_real_hours_when_the_clocks_change():
    # New York skips an hour on 10 March 2024; the database may answer in that time zone
    def local(day, hour, minute=0):
        return datetime(2024, 3, day, hour, minute, tzinfo=EASTERN)

    fills = []
    for symbol, minute in (("A", 0), ("B", 30)):
        for side, price, hour in (("buy", 50, 9), ("sell", 49, 10)):
            at = local(9, hour, minute)
            fills.append(fill(side, 1, price, symbol=symbol, executed_at=at))
    entered = fill("buy", 1, 10, symbol="NEW", executed_at=local(10, 11))  # 23.5 hours later
    assert pause(fills, [entered]).status == "break"
