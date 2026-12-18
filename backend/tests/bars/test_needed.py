"""Phase 10c Task 2: which bars the app still needs, as ranges of US trading days (API-P1-001)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.bars.needed import last_complete_day, missing

NY = ZoneInfo("America/New_York")


def test_a_fully_held_range_needs_nothing():
    days = {("MADE", date(2026, 6, d)) for d in (1, 2, 3, 4, 5)}
    assert missing([("MADE", date(2026, 6, 1), date(2026, 6, 5))], days, date(2026, 6, 30)) == []


def test_weekends_and_holidays_are_never_asked_for():
    # Friday 2026-07-03 is the observed Independence Day holiday
    found = missing([("MADE", date(2026, 7, 2), date(2026, 7, 7))], set(), date(2026, 7, 31))
    assert found == [
        {"symbol": "MADE", "from": "2026-07-02", "to": "2026-07-07", "days": 3},
    ]


def test_held_days_split_a_range():
    held = {("MADE", date(2026, 6, 3))}
    found = missing([("MADE", date(2026, 6, 1), date(2026, 6, 5))], held, date(2026, 6, 30))
    assert [(r["from"], r["to"], r["days"]) for r in found] == [
        ("2026-06-01", "2026-06-02", 2),
        ("2026-06-04", "2026-06-05", 2),
    ]


def test_overlapping_wants_are_merged_and_capped_at_the_last_complete_day():
    wants = [
        ("MADE", date(2026, 6, 1), date(2026, 6, 3)),
        ("MADE", date(2026, 6, 2), date(2026, 6, 12)),
    ]
    found = missing(wants, set(), date(2026, 6, 4))
    assert found == [{"symbol": "MADE", "from": "2026-06-01", "to": "2026-06-04", "days": 4}]


def test_symbols_are_kept_apart_and_sorted():
    wants = [
        ("ZED", date(2026, 6, 1), date(2026, 6, 1)),
        ("ABC", date(2026, 6, 1), date(2026, 6, 1)),
    ]
    assert [r["symbol"] for r in missing(wants, set(), date(2026, 6, 30))] == ["ABC", "ZED"]


def test_the_last_complete_day_waits_for_the_close():
    assert last_complete_day(datetime(2026, 6, 2, 15, 59, tzinfo=NY)) == date(2026, 6, 1)
    assert last_complete_day(datetime(2026, 6, 2, 16, 30, tzinfo=NY)) == date(2026, 6, 2)
    # a Saturday: Friday's bar is complete
    assert last_complete_day(datetime(2026, 6, 6, 9, 0, tzinfo=NY)) == date(2026, 6, 5)
