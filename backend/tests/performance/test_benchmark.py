"""Phase 10c Task 3: the S&P 500 line, as a return from the curve's first day (PERF-P1-001;
D10c-2, D10c-3). All prices are made up."""

from datetime import date
from decimal import Decimal as D

from app.performance.benchmark import benchmark

DAYS = [date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3), date(2026, 6, 4)]


def test_the_first_day_is_zero_and_later_days_follow_the_close():
    closes = {DAYS[0]: D("500"), DAYS[1]: D("510"), DAYS[2]: D("495"), DAYS[3]: D("500.5")}
    line, missing = benchmark(DAYS, closes)
    assert line == ["0", "0.02", "-0.01", "0.001"]
    assert missing == 0


def test_a_day_without_a_bar_repeats_the_last_close():
    closes = {DAYS[0]: D("500"), DAYS[1]: D("510"), DAYS[3]: D("520")}
    line, missing = benchmark(DAYS, closes)
    assert line == ["0", "0.02", "0.02", "0.04"]
    assert missing == 1


def test_a_close_before_the_first_day_is_the_start():
    closes = {date(2026, 5, 29): D("400"), DAYS[1]: D("440")}
    line, missing = benchmark(DAYS, closes)
    assert line == ["0", "0.1", "0.1", "0.1"]
    assert missing == 3


def test_no_close_on_or_before_the_first_day_is_no_data():
    line, missing = benchmark(DAYS, {DAYS[2]: D("500")})
    assert line == [None, None, None, None]
    assert missing == 3


def test_no_points():
    assert benchmark([], {DAYS[0]: D("1")}) == ([], 0)


def test_weekend_points_are_not_missing():
    sat = date(2026, 6, 6)
    line, missing = benchmark([DAYS[3], date(2026, 6, 5), sat], {DAYS[3]: D("500")})
    assert line == ["0", "0", "0"] and missing == 1
