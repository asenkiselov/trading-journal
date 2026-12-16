"""Task 1: breakdowns (PERF-P0-011; D9c-2, D9c-3). Made-up figures."""

from datetime import date

from app.performance.breakdowns import Facts, breakdowns
from tests.performance.helpers import made


def facts(**over):
    base = {"setup": None, "sector": None, "direction": "long", "entry": date(2024, 3, 4)}
    return Facts(**(base | over))


def rows(shown, name):
    return {row["label"]: row for row in shown[name]}


def test_setup_and_sector_groups_with_unassigned_ones():
    trades = [
        (facts(setup=("s1", "Breakout"), sector="Tech"), made(30, r=1.5)),
        (facts(setup=("s1", "Breakout"), sector="Tech"), made(-10, r=-0.5)),
        (facts(), made(5)),
    ]
    shown = breakdowns(trades)
    setups = rows(shown, "setup")
    assert list(setups) == ["Breakout", "No setup"]
    breakout = setups["Breakout"]
    assert breakout["key"] == "s1" and breakout["trades"] == 2 and breakout["net"] == "20.00"
    assert breakout["winRate"] == "0.5" and breakout["expectancy"] == "10.00"
    assert breakout["averageR"] == {"average": "0.5", "counted": 2, "of": 2}
    assert breakout["small"] is True
    assert rows(shown, "sector")["Unassigned"]["trades"] == 1
    assert rows(shown, "sector")["Tech"]["key"] == "Tech"


def test_fixed_groups_show_even_when_empty():
    shown = breakdowns([(facts(direction="short", entry=date(2024, 3, 9)), made(5, hold=0))])
    assert [r["label"] for r in shown["direction"]] == ["Long", "Short"]
    assert rows(shown, "direction")["Long"]["trades"] == 0
    assert rows(shown, "direction")["Long"]["winRate"] is None
    # Monday to Friday always; a weekend day only when a trade was entered on it
    days = [r["label"] for r in shown["weekday"]]
    assert days == ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    holds = rows(shown, "holding")
    assert list(holds) == ["Same day", "1-5 days", "6-20 days", "Over 20 days"]
    assert holds["Same day"]["trades"] == 1 and holds["Over 20 days"]["trades"] == 0


def test_holding_time_edges():
    trades = [(facts(), made(1, hold=d)) for d in (0, 1, 5, 6, 20, 21)]
    holds = rows(breakdowns(trades), "holding")
    counts = [holds[name]["trades"] for name in holds]
    assert counts == [1, 2, 2, 1]


def test_ten_trades_are_no_longer_a_small_sample():
    shown = breakdowns([(facts(), made(1)) for _ in range(10)])
    assert rows(shown, "direction")["Long"]["small"] is False
    assert rows(shown, "direction")["Short"]["small"] is True


def test_open_trades_are_left_out():
    shown = breakdowns([(facts(), made(5, is_open=True))])
    assert all(r["trades"] == 0 for r in shown["direction"])
    assert shown["setup"] == [] and shown["sector"] == []


def test_one_sector_whatever_its_capitals():
    # the sector limit compares sectors ignoring capitals, so the breakdown does too
    trades = [
        (facts(sector="Technology"), made(10)),
        (facts(sector="technology"), made(20)),
        (facts(sector="Technology"), made(5)),
    ]
    (sector,) = breakdowns(trades)["sector"]
    assert sector["label"] == "Technology" and sector["trades"] == 3 and sector["net"] == "35.00"
