"""Phase 10da Task 5: a plan against what was done (PLAN-P1-001; D10da-5). Made-up figures."""

from decimal import Decimal as D

from app.plans.actual import Done, Planned, compare


def planned(entry="50", stop="47", shares=100):
    return Planned(entry=D(entry), stop=D(stop), shares=shares)


def done(entry="50.5", shares="90", stop="47", why=None, adds=()):
    return Done(
        avg_entry=D(entry),
        shares=D(shares),
        original_stop=D(stop) if stop and not why else None,
        stop_why=why,
        adds=list(adds),
    )


def test_a_long_bought_above_the_plan_is_worse():
    found = compare("long", planned(), done())
    assert found["entry"] == {
        "planned": "50", "actual": "50.5", "difference": "-0.5", "percent": "-0.01",
    }  # fmt: skip
    assert found["shares"] == {"planned": 100, "actual": "90", "difference": "-10"}
    # the same stop price, 3.5 below the entry instead of 3: 0.5 wider
    assert found["stop"] == {
        "planned": "47", "actual": "47", "why": None, "difference": "0",
        "distance": {"planned": "3", "actual": "3.5", "change": "0.5", "percent": "0.166667"},
        "widerBy": "0.5",
    }  # fmt: skip


def test_a_short_sold_above_the_plan_is_better_and_its_stop_distance_counts():
    found = compare("short", planned("50", "53"), done("50.5", stop="53"))
    assert (found["entry"]["difference"], found["entry"]["percent"]) == ("0.5", "0.01")
    # 53 is 2.5 above 50.5 against 3 planned: tighter, no widerBy
    assert found["stop"]["distance"]["change"] == "-0.5" and "widerBy" not in found["stop"]


def test_a_long_stop_raised_with_the_entry_can_still_be_wider():
    # planned 50 / 48 (2 away); bought at 51 with the stop at 48.5 (2.5 away)
    found = compare("long", planned("50", "48"), done("51", stop="48.5"))
    assert found["stop"]["difference"] == "0.5" and found["stop"]["widerBy"] == "0.5"


def test_the_same_distance_is_neither():
    found = compare("long", planned("50", "48"), done("51", stop="49"))
    assert found["stop"]["distance"]["change"] == "0" and "widerBy" not in found["stop"]


def test_a_stop_the_rules_cannot_use_is_not_compared():
    for why in ("the stop of AAA is not set", "the stop of AAA is only an estimate"):
        found = compare("long", planned(), done(why=why))["stop"]
        assert found == {"planned": "47", "actual": None, "why": why, "difference": None,
                         "distance": None}  # fmt: skip


def test_no_planned_size_and_adds_are_listed():
    found = compare("long", Planned(D(50), D(47), None), done(adds=[(D(20), D("51.25"))]))
    assert found["shares"] == {"planned": None, "actual": "90", "difference": None}
    assert found["adds"] == [{"quantity": "20", "avgEntry": "51.25"}]


def test_a_tiny_difference_keeps_its_percent():
    found = compare("long", planned("1000"), done("1000.01"))
    assert found["entry"]["percent"] == "-0.00001"
