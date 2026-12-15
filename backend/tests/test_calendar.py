"""PLAN-P0-010: US trading days, used for plan expiry. Holiday lists are typed out by hand."""

from datetime import date, timedelta

from app.calendar import is_trading_day, trading_days_after

CLOSED = {
    2025: [
        "01-01",
        "01-20",
        "02-17",
        "04-18",
        "05-26",
        "06-19",
        "07-04",
        "09-01",
        "11-27",
        "12-25",
    ],
    2026: [
        "01-01",
        "01-19",
        "02-16",
        "04-03",
        "05-25",
        "06-19",
        "07-03",
        "09-07",
        "11-26",
        "12-25",
    ],
    2027: [
        "01-01",
        "01-18",
        "02-15",
        "03-26",
        "05-31",
        "06-18",
        "07-05",
        "09-06",
        "11-25",
        "12-24",
    ],
}


def test_every_day_of_three_years():
    for year, days in CLOSED.items():
        holidays = {date.fromisoformat(f"{year}-{d}") for d in days}
        day = date(year, 1, 1)
        while day.year == year:
            expected = day.weekday() < 5 and day not in holidays
            assert is_trading_day(day) == expected, day
            day += timedelta(days=1)


def test_new_year_on_a_saturday_is_not_moved_to_friday():
    # 2022-01-01 was a Saturday: 2021-12-31 was a trading day
    assert is_trading_day(date(2021, 12, 31))


def test_no_juneteenth_before_2022():
    assert is_trading_day(date(2021, 6, 18))


def test_ten_trading_days_after():
    # Monday 2026-11-23; Thanksgiving 26th closed
    assert trading_days_after(date(2026, 11, 23), 10) == date(2026, 12, 8)
    assert trading_days_after(date(2026, 12, 18), 1) == date(2026, 12, 21)
    # from a Saturday
    assert trading_days_after(date(2026, 12, 19), 1) == date(2026, 12, 21)
