"""RUL-P0-001 to 006: risk, size and counts. All figures are made up."""

from datetime import timedelta

import pytest

from app.rules import size
from app.rules.evaluate import checks
from app.rules.limits import LimitHistory, Saved
from tests.rules.factories import (
    ACCOUNT,
    MONDAY,
    START,
    D,
    facts,
    fill,
    last_moment,
    stop,
    tier,
    trade_of,
)


def check(function, found, limits, symbol="AAA", tranche=-1):
    mine = trade_of(found, symbol)
    return function(found, mine, last_moment(found, mine, tranche), limits)


# risk per trade (P0-001)


@pytest.mark.parametrize("level, status", [("45.5", "ok"), ("45.499", "break")])
def test_risk_exactly_at_the_limit_is_no_break(level, status):
    # 10 shares at 50; 0.45% of 10,000 is 45.00
    found = facts([fill("buy", 10, 50, order="o1")], {"o1": [stop(level)]})
    result = check(size.risk, found, tier(risk_per_trade="0.45"))
    assert (result.rule, result.status, result.limit) == ("riskPerTrade", status, D("0.45"))
    assert result.actual == (50 - D(level)) * 10 / 100
    assert (result.at, result.missing) == (START, ())


def test_risk_adds_up_over_entries_and_uses_the_original_stop():
    fills = [fill("buy", 10, 50, order="o1"), fill("buy", 10, 60, 1, order="o2")]
    stops = {"o1": [stop(48), stop(50, "move", at=0.5)], "o2": [stop(57, at=1)]}
    found = facts(fills, stops)
    assert check(size.risk, found, tier(risk_per_trade="0.45"), tranche=0).actual == D("0.2")
    after = check(size.risk, found, tier(risk_per_trade="0.45"))
    assert (after.status, after.actual) == ("break", D("0.5"))


def test_a_corrected_stop_replaces_the_one_typed_wrongly():
    stops = {"o1": [stop(5), stop(49, "correction", at=3)]}
    found = facts([fill("buy", 10, 50, order="o1")], stops)
    assert check(size.risk, found, tier(risk_per_trade="0.45")).actual == D("0.1")


def test_risk_of_a_short():
    found = facts([fill("sell", 10, 50, order="o1")], {"o1": [stop(55)]})
    assert check(size.risk, found, tier(risk_per_trade="0.45")).actual == D("0.5")


@pytest.mark.parametrize(
    "stops",
    [[], [stop(49, confirmed=False)], [stop(49, estimated=True)], [stop(51)], [stop(50)]],
)
def test_a_part_without_a_usable_stop_cannot_be_evaluated(stops):
    found = facts([fill("buy", 10, 50, order="o1")], {"o1": stops})
    result = check(size.risk, found, tier(risk_per_trade="0.45"))
    assert result.status == "cannot_evaluate" and result.missing


def test_a_known_break_is_not_lost_when_later_parts_fill_below_the_stop():
    fills = [fill("buy", 10, 50, order="o1"), fill("buy", 30, 44, 1, order="o1")]
    found = facts(fills, {"o1": [stop(45)]})
    mine, limits = trade_of(found), tier(risk_per_trade="0.45", total_open_risk="0.45")
    first = found.moments(mine.trade.tranches[0])[0]
    assert size.risk(found, mine, first, limits).status == "break"
    assert size.open_risk(found, mine, first, limits).status == "break"


def test_a_move_of_a_stop_that_disagrees_is_not_trusted():
    stops = {"o1": [stop(45), stop(49, "move", -0.1)]}
    found = facts([fill("buy", 10, 50, order="o1")], stops, disputed=["o1"])
    assert check(size.open_risk, found, tier(total_open_risk="9.5")).status == "cannot_evaluate"


def test_stops_that_disagree_cannot_be_evaluated():
    found = facts([fill("buy", 10, 50, order="o1")], {"o1": [stop(49)]}, disputed=["o1"])
    assert check(size.risk, found, tier(risk_per_trade="0.45")).status == "cannot_evaluate"


def test_a_known_part_above_the_limit_breaks_even_if_the_rest_is_unknown():
    fills = [fill("buy", 10, 50, order="o1"), fill("buy", 10, 60, 1, order="o2")]
    found = facts(fills, {"o1": [stop(40)]})
    result = check(size.risk, found, tier(risk_per_trade="0.45"))
    assert (result.status, result.actual) == ("break", D(1))


def test_without_a_limit_nothing_is_checked():
    found = facts([fill("buy", 10, 50, order="o1")], value=None)
    for function in (
        size.risk, size.position_size, size.open_positions, size.sector, size.open_risk,
        size.new_trades,
    ):  # fmt: skip
        result = check(function, found, tier())
        assert (result.status, result.limit) == ("not_checked", None)


# the account value


@pytest.mark.parametrize(
    "days, status",
    [
        ({-1: 10000}, "ok"),
        ({0: 10000}, "cannot_evaluate"),  # that day's own value was not known yet
        ({-5: 10000}, "ok"),
        ({-6: 10000}, "cannot_evaluate"),
        ({-3: 10000, -1: 1000}, "break"),  # the latest one counts
        ({-1: 0}, "cannot_evaluate"),
        ({-1: -5}, "cannot_evaluate"),
    ],
)
def test_the_account_value_is_of_the_day_before_at_most_5_days_old(days, status):
    values = {ACCOUNT: {MONDAY + timedelta(days=d): D(v) for d, v in days.items()}}
    found = facts([fill("buy", 10, 50, order="o1")], {"o1": [stop(48)]}, values=values)
    assert check(size.risk, found, tier(risk_per_trade="0.45")).status == status


def test_another_accounts_value_is_not_used():
    values = {("test", "B2"): {MONDAY - timedelta(days=1): D(10000)}}
    found = facts([fill("buy", 10, 50, order="o1")], {"o1": [stop(48)]}, values=values)
    assert check(size.risk, found, tier(risk_per_trade="0.45")).status == "cannot_evaluate"


# position size (P0-002)


def test_size_is_the_cost_of_the_open_shares_after_each_add():
    fills = [
        fill("buy", 10, 50, order="o1"),
        fill("sell", 5, 70, 1),
        fill("buy", 10, 60, 2, order="o2"),
    ]
    found = facts(fills)
    assert check(size.position_size, found, tier(position_size="8.5"), tranche=0).actual == 5
    after = check(size.position_size, found, tier(position_size="8.5"))
    assert (after.status, after.actual) == ("ok", D("8.5"))
    assert check(size.position_size, found, tier(position_size="8.49")).status == "break"


# open positions (P0-003)


def held(*symbols, sold=()):
    """One position per symbol, an hour apart; those in `sold` are closed before the last opens."""
    fills = [fill("buy", 1, 10, n / 24, symbol=s, order=s) for n, s in enumerate(symbols)]
    end = (len(symbols) - 1.5) / 24
    return fills + [fill("sell", 1, 10, end, symbol=s) for s in sold]


def test_the_new_position_counts_too():
    limits = tier(open_positions="3")
    assert check(size.open_positions, facts(held("A", "B", "C")), limits, "C").status == "ok"
    result = check(size.open_positions, facts(held("A", "B", "C", "D")), limits, "D")
    assert (result.status, result.limit, result.actual) == ("break", 3, 4)
    closed = facts(held("A", "B", "C", "D", sold=["A"]))
    assert check(size.open_positions, closed, limits, "D").status == "ok"


def test_later_trades_do_not_count():
    found = facts(held("A", "B", "C", "D"))
    assert check(size.open_positions, found, tier(open_positions="3"), "A").actual == 1


def test_trades_opened_in_the_same_second_are_told_apart():
    fills = [fill("buy", 1, 10, symbol=s, order=s, number=n) for n, s in enumerate("ABC", 1)]
    found = facts(fills)
    counts = [check(size.open_positions, found, tier(open_positions="2"), s).actual for s in "ABC"]
    assert counts == [1, 2, 3]


def test_positions_of_another_account_do_not_count():
    fills = held("A") + [fill("buy", 1, 10, 1, symbol="B", account="B2")]
    assert check(size.open_positions, facts(fills), tier(open_positions="1"), "B").actual == 1


def test_a_position_turned_around_by_one_fill_counts_once():
    fills = [fill("buy", 1, 10), fill("sell", 2, 10, 1)]
    assert check(size.open_positions, facts(fills), tier(open_positions="1")).actual == 1


# sector (P0-004)


def test_one_too_many_in_a_sector_breaks():
    sectors = {"A": "Energy", "B": "energy", "C": "Energy", "D": "Retail"}
    found = facts(held("A", "B", "D", "C"), sectors=sectors)
    result = check(size.sector, found, tier(positions_per_sector="2"), "C")
    assert (result.status, result.actual) == ("break", 3)
    assert check(size.sector, found, tier(positions_per_sector="3"), "C").status == "ok"


def test_an_unknown_sector_is_never_a_pass():
    limits = tier(positions_per_sector="2")
    new_unknown = facts(held("A"), sectors={})
    assert check(size.sector, new_unknown, limits, "A").status == "cannot_evaluate"
    # one known and one unknown: with the new one it could be 3
    could = facts(held("A", "B", "C"), sectors={"A": "Energy", "C": "Energy"})
    result = check(size.sector, could, limits, "C")
    assert result.status == "cannot_evaluate" and "B" in result.missing[0]
    # two at most, whatever the unknown one is
    cannot = facts(held("A", "B"), sectors={"B": "Energy"})
    assert check(size.sector, cannot, limits, "B").status == "ok"


# total open risk (P0-005)


def test_open_risk_sums_what_every_open_trade_can_lose():
    fills = [
        fill("buy", 10, 50, symbol="A", order="a"),
        fill("sell", 10, 20, 1, symbol="B", order="b"),
        fill("buy", 10, 30, 2, symbol="C", order="c"),
    ]
    stops = {"a": [stop(45)], "b": [stop(22, at=1)], "c": [stop(29, at=2)]}
    result = check(size.open_risk, facts(fills, stops), tier(total_open_risk="0.8"), "C")
    assert (result.status, result.actual) == ("ok", D("0.8"))
    result = check(size.open_risk, facts(fills, stops), tier(total_open_risk="0.79"), "C")
    assert result.status == "break"


def test_a_trade_with_a_locked_in_gain_does_not_offset_another():
    fills = [
        fill("buy", 10, 50, symbol="A", order="a"),
        fill("buy", 10, 30, 2, symbol="C", order="c"),
    ]
    stops = {"a": [stop(45), stop(60, "move", at=1)], "c": [stop(25, at=2)]}
    assert check(size.open_risk, facts(fills, stops), tier(total_open_risk="9.5"), "C").actual == D(
        "0.5"
    )


def test_a_stop_moved_later_is_not_known_yet():
    stops = {"o1": [stop(45), stop(49, "move", at=3)]}
    found = facts([fill("buy", 10, 50, order="o1")], stops)
    assert check(size.open_risk, found, tier(total_open_risk="9.5")).actual == D("0.5")


def test_only_the_shares_still_open_are_at_risk():
    fills = [
        fill("buy", 10, 50, symbol="A", order="a"),
        fill("sell", 4, 55, 1, symbol="A"),
        fill("buy", 1, 30, 2, symbol="C", order="c"),
    ]
    stops = {"a": [stop(45)], "c": [stop(29, at=2)]}
    assert check(size.open_risk, facts(fills, stops), tier(total_open_risk="9.5"), "C").actual == D(
        "0.31"
    )


def test_open_risk_with_an_unknown_stop():
    fills = [
        fill("buy", 10, 50, symbol="A", order="a"),
        fill("buy", 10, 30, 2, symbol="C", order="c"),
    ]
    found = facts(fills, {"a": [stop(45)]})
    result = check(size.open_risk, found, tier(total_open_risk="0.5"), "C")
    assert result.status == "cannot_evaluate" and "C" in result.missing[0]
    assert check(size.open_risk, found, tier(total_open_risk="0.49"), "C").status == "break"


# new trades per day (P0-006)


def test_new_trades_are_counted_per_eastern_day():
    limits = tier(new_trades_per_day="2")
    found = facts(held("A", "B", "C"))
    assert [check(size.new_trades, found, limits, s).status for s in "ABC"] == ["ok", "ok", "break"]
    # 23:30 and 00:30 in New York are two days, though one day in UTC
    late = [fill("buy", 1, 10, 13.5 / 24, symbol="A"), fill("buy", 1, 10, 14.5 / 24, symbol="B")]
    assert check(size.new_trades, facts(late), limits, "B").actual == 1


def test_an_add_is_no_new_trade_and_a_closed_one_still_counts():
    fills = [fill("buy", 1, 10, order="o1"), fill("buy", 1, 10, 0.01, order="o2")]
    fills += [fill("sell", 2, 10, 0.02), fill("buy", 1, 10, 0.03, symbol="B")]
    assert check(size.new_trades, facts(fills), tier(new_trades_per_day="1"), "B").actual == 2


def test_a_small_first_part_beyond_the_stop_does_not_block_the_whole_order():
    fills = [fill("buy", 1, "49.98", order="o1"), fill("buy", 99, "50.5", 0.001, order="o1")]
    limits = tier(risk_per_trade="0.6", total_open_risk="0.6")
    history = LimitHistory([Saved(START - timedelta(days=9), limits)])
    found = facts(fills, {"o1": [stop(50)]}, limits=history)
    results = {c.rule: c.status for c in checks(found, trade_of(found))}
    assert (results["riskPerTrade"], results["totalOpenRisk"]) == ("ok", "ok")
