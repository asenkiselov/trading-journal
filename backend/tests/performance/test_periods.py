"""Task 1: weeks and months of closed trades (PERF-P0-005, 006; D9b-1, D9b-2). Made-up figures."""

from datetime import date

from app.performance.periods import months, weeks
from tests.performance.helpers import made

TODAY = date(2024, 3, 20)  # a Wednesday


def test_weeks_run_monday_to_sunday_by_exit_date_newest_first():
    closed = [
        (date(2024, 3, 4), made(30, r=1.5)),  # Monday
        (date(2024, 3, 10), made(-10, r=-0.5)),  # Sunday: same week
        (date(2024, 3, 11), made(0, r=0)),  # next Monday
    ]
    rows = weeks(closed, TODAY)
    assert [r["week"] for r in rows] == ["2024-03-18", "2024-03-11", "2024-03-04"]
    first = rows[-1]
    assert first == {
        "week": "2024-03-04", "trades": 2, "wins": 1, "losses": 1, "breakEven": 0,
        "net": "20.00", "winRate": "0.5",
    }  # fmt: skip
    assert rows[1]["breakEven"] == 1 and rows[1]["winRate"] is None


def test_empty_weeks_are_listed_with_zeros_and_nulls():
    rows = weeks([(date(2024, 3, 4), made(5))], TODAY)
    empty = rows[0]
    assert empty == {
        "week": "2024-03-18", "trades": 0, "wins": 0, "losses": 0, "breakEven": 0,
        "net": "0.00", "winRate": None,
    }  # fmt: skip


def test_months_add_average_r_with_its_sample():
    closed = [
        (date(2024, 1, 31), made(30, r=1.5)),
        (date(2024, 3, 1), made(-10, r=-0.5)),
        (date(2024, 3, 15), made(20, needs_review=True)),
    ]
    rows = months(closed, TODAY)
    assert [r["month"] for r in rows] == ["2024-03", "2024-02", "2024-01"]
    march = rows[0]
    assert march["trades"] == 2 and march["net"] == "10.00"
    assert march["averageR"] == {"average": "-0.5", "counted": 1, "of": 2}
    assert rows[1]["trades"] == 0 and rows[1]["averageR"]["average"] is None


def test_the_range_can_start_earlier_than_the_first_trade():
    rows = months([], TODAY, first=date(2024, 2, 10))
    assert [r["month"] for r in rows] == ["2024-03", "2024-02"]
    assert weeks([], TODAY) == [] and months([], TODAY) == []


def test_a_trade_exited_in_the_future_is_still_listed():
    # a clock behind the broker's must not drop a trade
    rows = weeks([(date(2024, 3, 25), made(5))], TODAY)
    assert rows[0]["week"] == "2024-03-25" and rows[0]["trades"] == 1
