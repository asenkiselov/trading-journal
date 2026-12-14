"""RUL-P0-007 to 011 and 014: stops and entry discipline. All figures are made up."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.rules import entry
from app.rules.models import TickerBan
from tests.rules.factories import START, D, facts, fill, last_moment, stop, tier, trade_of

ONE = [fill("buy", 10, 50, order="o1")]
# START is 10:00 in New York; its day ends 14 hours later
DAY_END = START + timedelta(hours=14)


# no stop (P0-007)


def no_stop(stops=(), synced_at=None, **more):
    found = facts(ONE, {"o1": list(stops)}, synced_at=synced_at, **more)
    return entry.no_stop(found, trade_of(found), 0)


@pytest.mark.parametrize(
    "synced_at, status",
    [
        (None, "cannot_evaluate"),
        (DAY_END - timedelta(seconds=1), "cannot_evaluate"),
        (DAY_END, "break"),
        (DAY_END + timedelta(days=1), "break"),
    ],
)
def test_a_missing_stop_breaks_only_after_the_day_and_a_sync(synced_at, status):
    result = no_stop(synced_at=synced_at)
    assert (result.rule, result.status, result.at, result.tranche) == ("noStop", status, START, 0)
    assert bool(result.missing) == (status == "cannot_evaluate")


def test_a_stop_entered_later_is_accepted_and_reported():
    late = DAY_END + timedelta(days=3)
    assert no_stop([stop(48)], late).entered_late is False
    result = no_stop([stop(48, entered=2)], late)
    assert (result.status, result.entered_late) == ("ok", True)
    # correcting it later does not make it late
    assert not no_stop([stop(8), stop(48, "correction", entered=2)], late).entered_late


@pytest.mark.parametrize("unsure", [{"confirmed": False}, {"estimated": True}])
def test_a_stop_that_is_not_certain_is_neither_a_pass_nor_a_break(unsure):
    assert no_stop([stop(48, **unsure)], DAY_END).status == "cannot_evaluate"


# distance (P0-007)


def distance(price, fills=ONE, limit="6.0", day=-1, **kind):
    found = facts(fills, {"o1": [stop(price, **kind)]})
    mine = trade_of(found)
    moment = found.day_ends(mine.trade.tranches[0])[day]
    return entry.stop_distance(found, mine, 0, moment, tier(stop_distance=limit))


def test_a_distance_too_wide_on_the_first_day_is_not_undone_by_later_parts():
    days = [fill("buy", 10, 50, order="o1"), fill("buy", 30, 44, 1, order="o1")]
    assert distance(46, days, day=0).status == "break"
    assert distance(46, days, day=1).status == "cannot_evaluate"


def test_distance_from_the_average_entry_price():
    assert (distance(47).status, distance(47).actual) == ("ok", 6)
    assert distance("46.99").status == "break"
    assert distance(47, estimated=True).status == "cannot_evaluate"
    parts = [fill("buy", 10, 50, order="o1"), fill("buy", 10, 48, 0.01, order="o1")]
    assert distance("46.06", parts).actual == 6
    assert distance("53.01", [fill("sell", 10, 50, order="o1")]).status == "break"
    found = facts(ONE, {"o1": [stop(1)]})
    mine = trade_of(found)
    nothing = entry.stop_distance(found, mine, 0, last_moment(found, mine), tier())
    assert nothing.status == "not_checked"


# stop moves (P0-008)


def moved(side, *stops):
    found = facts([fill(side, 10, 50, order="o1")], {"o1": list(stops)})
    return [(c.status, c.limit, c.actual) for c in entry.stop_moves(found, trade_of(found))]


def test_a_stop_may_only_move_with_the_profit():
    assert moved(
        "buy", stop(45), stop(46, "move", 1), stop(46, "move", 2), stop(44, "move", 3)
    ) == [
        ("ok", 45, 46),
        ("ok", 46, 46),
        ("break", 46, 44),
    ]
    assert moved("sell", stop(55), stop(54, "move", 1), stop(56, "move", 2)) == [
        ("ok", 55, 54),
        ("break", 54, 56),
    ]


def test_moves_are_judged_in_the_order_they_were_made_not_typed():
    assert moved("buy", stop(45), stop(47, "move", 2), stop(46, "move", 1)) == [
        ("ok", 45, 46),
        ("ok", 46, 47),
    ]


def test_correcting_a_typing_mistake_is_no_move():
    assert moved("buy", stop(48), stop(45, "correction", 1)) == []
    assert moved("buy", stop(54), stop(45, "correction", 2), stop(46, "move", 1)) == [
        ("ok", 45, 46)
    ]


def test_a_move_from_an_uncertain_stop_cannot_be_judged():
    (first, second) = moved(
        "buy", stop(45, estimated=True), stop(46, "move", 1), stop(45, "move", 2)
    )
    assert (first[0], second) == ("cannot_evaluate", ("break", 46, 45))


def test_moves_merged_from_two_entries_that_disagree_cannot_be_judged():
    stops = [stop(45), stop(47, "move", 1), stop(40), stop(42, "move", 2)]
    found = facts(ONE, {"o1": stops}, disputed=["o1"])
    assert {c.status for c in entry.stop_moves(found, trade_of(found))} == {"cannot_evaluate"}


def test_a_move_dated_when_no_shares_were_held_is_neither_a_pass_nor_a_break():
    fills = [*ONE, fill("sell", 10, 51, 1)]
    for price in (44, 46):
        found = facts(fills, {"o1": [stop(45), stop(price, "move", 4)]})
        (move,) = entry.stop_moves(found, trade_of(found))
        assert move.status == "cannot_evaluate" and move.missing


# banned (P0-009)


def test_an_entry_or_add_inside_a_ban_breaks():
    ban = TickerBan(
        symbol="AAA",
        from_date=date(2024, 3, 5),
        until_date=date(2024, 3, 6),
        saved_at=datetime(2024, 3, 4, 20, tzinfo=UTC),
        ended_at=None,
    )
    fills = [*ONE, fill("buy", 1, 51, 1, order="o2"), fill("buy", 1, 52, 3, order="o3")]
    found = facts(fills, bans=[ban])
    results = [entry.banned(found, trade_of(found), n) for n in range(3)]
    assert [(r.status, r.tranche) for r in results] == [("ok", 0), ("break", 1), ("ok", 2)]


def test_any_part_of_an_order_filled_inside_a_ban_breaks():
    ban = TickerBan(
        symbol="AAA",
        from_date=date(2024, 3, 5),
        until_date=date(2024, 3, 6),
        saved_at=datetime(2024, 3, 4, 20, tzinfo=UTC),
        ended_at=None,
    )
    found = facts([*ONE, fill("buy", 50, 50, 1, order="o1")], bans=[ban])
    result = entry.banned(found, trade_of(found), 0)
    assert (result.status, result.at) == ("break", START + timedelta(days=1))


def test_a_ban_on_the_former_name_of_a_ticker_still_counts():
    ban = TickerBan(
        symbol="OLD",
        from_date=date(2024, 3, 4),
        until_date=date(2024, 3, 6),
        saved_at=START - timedelta(hours=1),
        ended_at=None,
    )
    found = facts(ONE, bans=[ban])
    assert entry.banned(found, trade_of(found), 0).status == "ok"
    trade_of(found).former = ("OLD",)
    assert entry.banned(found, trade_of(found), 0).status == "break"


# add to a loser (P0-010)


@pytest.mark.parametrize(
    "side, price, status",
    [("buy", "49.99", "break"), ("buy", 50, "ok"), ("sell", "50.01", "break")],
)
def test_an_add_worse_than_the_average_entry(side, price, status):
    found = facts([fill(side, 10, 50, order="o1"), fill(side, 5, price, 1, order="o2")])
    result = entry.add_to_loser(found, trade_of(found), 1)
    assert (result.status, result.limit, result.actual) == (status, 50, D(price))


def test_only_the_shares_open_at_that_moment_make_the_average():
    fills = [
        fill("buy", 10, 40, order="o1"),
        fill("buy", 10, 60, 1, order="o2"),
        fill("sell", 10, 65, 2),  # the first bought go first, so the average is 60 now
        fill("buy", 10, 55, 3, order="o3"),
        fill("buy", 10, 90, 4, order="o4"),  # later, so it does not count
    ]
    found = facts(fills)
    result = entry.add_to_loser(found, trade_of(found), 2)
    assert (result.status, result.limit) == ("break", 60)


def test_a_later_day_of_the_same_order_does_not_undo_a_bad_add():
    worse = [*ONE, fill("buy", 5, 48, 1, order="o2")]
    found = facts([*worse, fill("buy", 5, 60, 2, order="o2")])
    result = entry.add_to_loser(found, trade_of(found), 1)
    assert (result.status, result.actual, result.at) == ("break", 48, START + timedelta(days=1))
    # within a day the order has one price: its average
    found = facts([*worse, fill("buy", 5, 60, 1.01, order="o2")])
    assert entry.add_to_loser(found, trade_of(found), 1).status == "ok"


def test_each_day_of_an_order_is_compared_with_the_shares_held_that_day():
    # day 2 buys at 45 what cost 55 on average: the good price of day 1 does not hide it
    hidden = [fill("buy", 10, 60, 1, order="o2"), fill("buy", 10, 45, 2, order="o2")]
    found = facts([*ONE, *hidden])
    result = entry.add_to_loser(found, trade_of(found), 1)
    assert (result.status, result.limit, result.actual) == ("break", 55, 45)
    # the cheap shares are sold, then the order fills above the average of what is left
    found = facts([
        fill("buy", 10, 40, order="o1"),
        fill("buy", 10, 60, 1, order="o2"),
        fill("buy", 5, 55, 2, order="o3"),
        fill("sell", 10, 70, 3),
        fill("buy", 1, 62, 3.1, order="o3"),
    ])  # fmt: skip
    assert entry.add_to_loser(found, trade_of(found), 2).status == "ok"


# re-entry (P0-011)


@pytest.mark.parametrize(
    "gap, exit_price, status", [(7, 49, "break"), (8, 49, "ok"), (2, 51, "ok"), (2, 50, "ok")]
)
def test_re_entry_after_a_loss(gap, exit_price, status):
    fills = [fill("buy", 1, 50), fill("sell", 1, exit_price, 1), fill("buy", 1, 50, 1 + gap)]
    found = facts(fills)
    assert entry.re_entry(found, trade_of(found)).status == status


def test_a_win_in_between_does_not_hide_an_earlier_loss():
    fills = [
        fill("buy", 1, 50),
        fill("sell", 1, 49, 1),
        fill("buy", 1, 50, 2),
        fill("sell", 1, 60, 3),
    ]
    found = facts([*fills, fill("buy", 1, 50, 4)])
    result = entry.re_entry(found, trade_of(found))
    assert (result.status, result.limit, result.actual) == ("break", 7, 3)


def test_turning_a_loser_around_is_a_re_entry_but_another_ticker_is_not():
    found = facts([fill("buy", 1, 50), fill("sell", 2, 49, 1)])
    assert entry.re_entry(found, trade_of(found)).status == "break"
    assert entry.re_entry(found, trade_of(found, number=0)).status == "ok"
    other = facts([fill("buy", 1, 50), fill("sell", 1, 49, 1), fill("buy", 1, 5, 2, symbol="B")])
    assert entry.re_entry(other, trade_of(other, "B")).status == "ok"


def test_a_borrow_fee_not_charged_yet_does_not_make_a_win_a_loss():
    fills = [fill("sell", 1, 50), fill("buy", 1, "49.9", 1), fill("sell", 1, 50, 1.1)]
    charged = lambda day: [("AAA", date(2024, 3, day), "1")]  # noqa: E731
    for day, status in ((4, "break"), (5, "ok"), (6, "ok")):
        found = facts(fills, trade_fees=charged(day))
        assert entry.re_entry(found, trade_of(found)).status == status


# no plan (P0-014)


def test_no_plan():
    found = facts(ONE, no_plan=["AAA"])
    assert entry.no_plan(found, trade_of(found)).status == "break"
    found = facts(ONE)
    assert entry.no_plan(found, trade_of(found)).status == "ok"
    trade_of(found).has_setup = False  # the user has said neither yet
    assert entry.no_plan(found, trade_of(found)).status == "cannot_evaluate"
