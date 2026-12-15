"""RUL-P1-001: what the next new trade may still add. All figures are made up."""

from datetime import datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.journal.grouping import EASTERN
from app.rules.evaluate import checks
from app.rules.facts import Facts
from app.rules.limits import LimitHistory
from app.rules.room import room, rooms
from tests.rules.factories import ACCOUNT, START, D, facts, fill, stop, tier, trade_of
from tests.rules.test_loss import round_trip
from tests.rules.test_properties import given_limits, journals, limits

LATER = START + timedelta(days=0.4)
LOSSES = ("lossPerDay", "lossPerWeek", "lossPerMonth")


def seen(fills, stops=None, at=LATER, limit_set=None, **more):
    return room(facts(fills, stops, limits=given_limits(limit_set or tier()), **more), ACCOUNT, at)


def item(found, rule):
    return next(i for i in found["items"] if i["rule"] == rule)


def figures(found, rule):
    return {k: item(found, rule)[k] for k in ("used", "left", "full", "missing")}


def test_counts_left():
    limit_set = tier(open_positions="3", new_trades_per_day="2")
    fills = [fill("buy", 10, 50, -3, symbol="A"), fill("buy", 10, 50, 0, symbol="B")]
    found = seen(fills, limit_set=limit_set)
    assert figures(found, "openPositions") == {"used": 2, "left": 1, "full": False, "missing": []}
    assert figures(found, "newTradesPerDay") == {"used": 1, "left": 1, "full": False, "missing": []}
    # over the limit is no room, not less than none
    fills += [fill("buy", 1, 50, 0.1, symbol=s) for s in "CDE"]
    found = seen(fills, limit_set=limit_set)
    assert (item(found, "openPositions")["left"], item(found, "openPositions")["used"]) == (0, 5)
    assert found["state"] == "blocked"


def test_an_add_is_not_a_new_trade_and_a_closed_one_is():
    limit_set = tier(new_trades_per_day="2", open_positions="2")
    fills = [fill("buy", 1, 50, 0, order="a"), fill("buy", 1, 50, 0.01, order="b")]
    assert item(seen(fills, limit_set=limit_set), "newTradesPerDay")["used"] == 1
    closed = [*fills, fill("sell", 2, 50, 0.02)]
    found = seen(closed, limit_set=limit_set)
    assert item(found, "newTradesPerDay")["used"] == 1
    assert item(found, "openPositions")["used"] == 0


def test_open_risk_left_in_percent_and_dollars():
    limit_set = tier(total_open_risk="1.5")
    stops = {"a": [stop(45)], "b": [stop(40), stop(52, "move", 0.1)]}
    fills = [fill("buy", 10, 50, order="a"), fill("buy", 10, 50, symbol="B", order="b")]
    found = item(seen(fills, stops, limit_set=limit_set), "totalOpenRisk")
    # A risks 50 of 10,000; B has its stop above the entry and risks nothing
    assert (found["used"], found["left"]) == (D("0.5"), D("1"))
    assert (found["usedUsd"], found["leftUsd"]) == (50, 100)


def test_what_is_unknown_is_never_room():
    limit_set = tier(total_open_risk="1.5")
    fills = [fill("buy", 10, 50, order="a"), fill("buy", 10, 50, symbol="BBB", order="b")]
    found = seen(fills, {"a": [stop(45)]}, limit_set=limit_set)
    risk = item(found, "totalOpenRisk")
    assert (risk["used"], risk["left"], risk["leftUsd"], risk["full"]) == (
        D("0.5"),
        None,
        None,
        None,
    )
    assert risk["missing"] == ["the stop of BBB is not set"]
    assert found["state"] == "unknown"
    # what is known is already too much
    found = seen(fills, {"a": [stop(30)]}, limit_set=limit_set)
    risk = item(found, "totalOpenRisk")
    assert (risk["left"], risk["full"], found["state"]) == (0, True, "blocked")


def test_without_an_account_value_percent_limits_are_not_known():
    limit_set = tier(total_open_risk="1.5", loss_per_day="0.5", open_positions="4")
    found = seen([], limit_set=limit_set, value=None)
    for rule in ("totalOpenRisk", "lossPerDay"):
        assert item(found, rule)["left"] is None
        assert "account value before 2024-03-04" in item(found, rule)["missing"][0]
    assert item(found, "openPositions")["left"] == 4
    assert found["state"] == "unknown"


def test_a_blank_limit_is_neither_room_nor_missing():
    found = seen([fill("buy", 1, 50)], value=None)
    for i in found["items"]:
        assert (i["limit"], i["left"], i["full"]) == (None, None, False)
    assert item(found, "openPositions")["used"] == 1
    assert found["state"] == "no_limits"


def test_an_execution_dated_ahead_leaves_nothing_certain():
    """The form takes times up to a day ahead, for example after a slip of the time zone."""
    limit_set = tier(open_positions="1", total_open_risk="1.5", loss_per_day="0.3")
    ahead = fill("buy", 10, 50, 0.6, symbol="BBB")
    found = seen([ahead], limit_set=limit_set)
    assert (item(found, "openPositions")["left"], found["state"]) == (None, "unknown")
    for rule in ("openPositions", "totalOpenRisk", "lossPerDay"):
        assert item(found, rule)["missing"] == ["an execution of BBB is dated later than now"]
    # what is used up stays used up
    found = seen([ahead, fill("buy", 1, 50)], limit_set=limit_set)
    assert (item(found, "openPositions")["left"], found["state"]) == (0, "blocked")
    # another account is not touched by it
    other = room(facts([ahead], limits=given_limits(limit_set)), ("test", "A2"), LATER)
    assert item(other, "openPositions")["left"] == 1


def test_the_size_of_a_trade_needs_the_account_value_too():
    for limit in ("risk_per_trade", "position_size"):
        limit_set = tier(**{limit: "0.5"}, open_positions="4")
        found = seen([], limit_set=limit_set, value=None)
        assert found["state"] == "unknown"
        assert found["missing"] == ["the account value before 2024-03-04"]
        found = seen([], limit_set=limit_set)
        assert (found["state"], found["missing"]) == ("room", [])


@pytest.mark.parametrize(
    "limit", ["risk_per_trade", "position_size", "stop_distance", "positions_per_sector"]
)
def test_a_limit_of_zero_for_each_trade_leaves_no_room(limit):
    """Every new trade has a size, a stop and a sector, so none can be within 0."""
    zero = "0" if limit == "positions_per_sector" else "0.0"
    found = seen([], limit_set=tier(**{limit: zero}, open_positions="4"))
    assert (found["state"], found["zero"]) == ("blocked", [limit_names[limit]])
    assert seen([], limit_set=tier(**{limit: "1" if zero == "0" else "0.5"}))["zero"] == []


limit_names = {
    "risk_per_trade": "riskPerTrade",
    "position_size": "positionSize",
    "stop_distance": "stopDistance",
    "positions_per_sector": "positionsPerSector",
}


def test_risk_that_is_not_known_is_said_whatever_the_limit():
    fills = [fill("buy", 10, 50, order="a"), fill("buy", 10, 50, symbol="BBB", order="b")]
    for limit_set in (tier(), tier(total_open_risk="0.1")):
        risk = item(seen(fills, {"a": [stop(45)]}, limit_set=limit_set), "totalOpenRisk")
        assert (risk["used"], risk["missing"]) == (D("0.5"), ["the stop of BBB is not set"])


@pytest.mark.parametrize(
    "result, left, full",
    [("-10", "0.2", False), ("-30", "0", True), ("-45", "0", True), ("20", "0.3", False)],
)
def test_the_loss_left(result, left, full):
    found = seen(round_trip(result, 0.1, "A"), limit_set=tier(loss_per_day="0.3"))
    day = item(found, "lossPerDay")
    assert (day["left"], day["full"]) == (D(left), full)
    assert day["leftUsd"] == D(left) * 100


def test_a_period_without_a_loss_is_never_used_up():
    """As in the checks: a limit of 0 is reached by a loss, not by nothing."""
    found = seen([], limit_set=tier(loss_per_day="0.0"))
    assert (item(found, "lossPerDay")["left"], item(found, "lossPerDay")["full"]) == (0, False)


def test_dollars_left_are_never_rounded_up():
    found = seen([], limit_set=tier(loss_per_day="0.3"), value="3333.33")
    assert item(found, "lossPerDay")["leftUsd"] == D("9.99")


def test_the_pause_after_two_losses():
    fills = [*round_trip(-5, 0.1, "A"), *round_trip(-5, 0.2, "B")]
    ends = START + timedelta(days=1.2)
    found = seen(fills)
    assert found["pauseUntil"] == ends
    assert found["state"] == "blocked"
    assert seen(fills, at=ends)["pauseUntil"] is None
    assert seen([*fills, *round_trip(1, 0.3, "C")])["pauseUntil"] is None


def test_the_day_is_of_new_york():
    limit_set = tier(new_trades_per_day="1", loss_per_day="0.3")
    evening = datetime(2024, 3, 8, 20, 30, tzinfo=EASTERN)  # already the 9th in UTC
    days = (evening - START).total_seconds() / 86400
    fills = round_trip(-30, days, "A")
    late = seen(fills, at=evening + timedelta(hours=3), limit_set=limit_set)
    assert (item(late, "newTradesPerDay")["full"], item(late, "lossPerDay")["full"]) == (True, True)
    # the clocks change in the night to the 10th
    for day in (9, 10, 11):
        found = seen(fills, at=datetime(2024, 3, day, 0, 1, tzinfo=EASTERN), limit_set=limit_set)
        assert item(found, "newTradesPerDay")["left"] == 1
        assert item(found, "lossPerDay")["full"] is False


def test_only_the_limits_in_force_now_count():
    found = facts([], limits=LimitHistory([]))
    assert room(found, ACCOUNT, LATER)["state"] == "no_limits"


def test_accounts_that_are_listed():
    old = fill("buy", 1, 50, -70, account="old", symbol="X")
    gone = [old, fill("sell", 1, 50, -69, account="old", symbol="X")]
    held = fill("buy", 1, 50, -70, account="held", symbol="X")
    recent = [
        fill(side, 1, 50, at, account="now", symbol="X") for side, at in (("buy", -1), ("sell", 0))
    ]
    found = facts([*gone, held, *recent])
    assert [r["account"] for r in rooms(found, LATER)] == ["A1", "held", "now"]
    assert rooms(Facts([], {}, {}, {}, {}, LimitHistory([])), LATER) == []


def statuses(fills, stops, limit_set, at, entry_stop=None):
    """How the checks judge a trade in a new ticker opened at that moment."""
    days = (at - START) / timedelta(days=1)
    added = fill("buy", 10, 50, days, symbol="NEW", order="new")
    stops = stops | {"new": [stop(entry_stop, at=days)] if entry_stop is not None else []}
    found = facts([*fills, added], stops, limits=given_limits(limit_set))
    return {c.rule: c.status for c in checks(found, trade_of(found, "NEW"))}


@settings(max_examples=400, deadline=None)
@given(journals(), limits, st.integers(0, 48))
def test_no_room_exactly_when_the_next_trade_breaks_the_rule(journal, limit_set, quarter):
    fills, stops = journal
    at = START + timedelta(days=quarter / 4, seconds=1)
    fills = [f for f in fills if f.executed_at < at]
    found = seen(fills, stops, at=at, limit_set=limit_set)
    judged = statuses(fills, stops, limit_set, at)
    for rule in ("openPositions", "newTradesPerDay", *LOSSES):
        assert item(found, rule)["full"] is (judged[rule] == "break"), rule
    assert (found["pauseUntil"] is not None) == (judged["pauseAfterLosses"] == "break")


@settings(max_examples=400, deadline=None)
@given(journals(), st.sampled_from(["0.4", "3.0", "40.0"]))
def test_the_open_risk_left_can_be_used_up_exactly(journal, percent):
    fills, stops = journal
    limit_set, at = tier(total_open_risk=percent), START + timedelta(days=11)
    risk = item(seen(fills, stops, at=at, limit_set=limit_set), "totalOpenRisk")
    if risk["left"] is None:
        assert statuses(fills, stops, limit_set, at, 40)["totalOpenRisk"] != "ok"
        return
    # ten shares bought at 50 lose ten times the distance to the stop
    exact = 50 - risk["leftUsd"] / 10
    if exact == 50 or exact <= 0:
        return
    assert statuses(fills, stops, limit_set, at, exact)["totalOpenRisk"] == "ok"
    assert statuses(fills, stops, limit_set, at, exact - D("0.001"))["totalOpenRisk"] == "break"
