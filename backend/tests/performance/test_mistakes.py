"""Task 2: cost of mistakes (PERF-P0-012; D-023, D9c-4, D9c-5). Made-up figures."""

from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from app.performance.mistakes import Marks, mistakes
from tests.performance.helpers import made


def marks(rules=(), tags=(), linked=False):
    return Marks(rules=frozenset(rules), tags=frozenset(tags), linked=linked)


def by(rows):
    return {row["key"]: row for row in rows}


def test_broken_against_clean():
    trades = [
        (marks(rules=["noStop"]), made(-50, r=-2)),
        (marks(rules=["noStop", "reEntry"]), made(-10)),
        (marks(), made(30, r=1)),
        (marks(), made(5, is_open=True)),  # open: no result yet
    ]
    shown = mistakes(trades)
    overall = by(shown["overall"])
    assert overall["broken"]["label"] == "With a break" and overall["broken"]["net"] == "-60.00"
    assert overall["broken"]["trades"] == 2 and overall["clean"]["trades"] == 1
    assert overall["clean"]["expectancy"] == "30.00"


def test_per_rule_rows_overlap_and_are_ordered_by_trades():
    trades = [
        (marks(rules=["noStop"]), made(-50)),
        (marks(rules=["noStop", "reEntry"]), made(-10)),
    ]
    rules = mistakes(trades)["byRule"]
    assert [r["key"] for r in rules] == ["noStop", "reEntry"]
    assert rules[0]["trades"] == 2 and rules[1]["trades"] == 1
    # a trade with two breaks is in both rows: the rows are more than the trades
    assert sum(r["trades"] for r in rules) == 3


def test_per_mistake_tag_with_a_row_for_none():
    trades = [
        (marks(tags=[("t1", "Chased")]), made(-20)),
        (marks(tags=[("t1", "Chased"), ("t2", "Too big")]), made(-30)),
        (marks(), made(10)),
    ]
    tags = mistakes(trades)["byTag"]
    assert [(r["key"], r["label"], r["trades"]) for r in tags] == [
        ("t1", "Chased", 2), ("t2", "Too big", 1), (None, "No mistake tag", 1),
    ]  # fmt: skip


def test_planned_unplanned_and_not_checked():
    trades = [
        (marks(linked=True), made(40)),  # planned
        (marks(rules=["noPlan"]), made(-10)),  # unplanned
        (marks(rules=["planTooSoon"], linked=True), made(-5)),  # linked, but too soon
        (marks(rules=["planFail"], linked=True), made(-1)),
        (marks(), made(7)),  # neither: from before plans, say
    ]
    plans = by(mistakes(trades)["plans"])
    assert list(plans) == ["planned", "unplanned", "unchecked"]
    assert plans["planned"]["trades"] == 1 and plans["planned"]["net"] == "40.00"
    assert plans["unplanned"]["trades"] == 3 and plans["unplanned"]["net"] == "-16.00"
    assert plans["unchecked"]["trades"] == 1 and plans["unchecked"]["label"] == "Not checked"


def test_nothing_at_all():
    shown = mistakes([])
    assert [r["trades"] for r in shown["overall"]] == [0, 0]
    assert shown["byRule"] == [] and shown["byTag"] == []
    assert shown["overall"][0]["winRate"] is None


rule = st.sampled_from(["noStop", "reEntry", "noPlan", "planFail", "planTooSoon"])
mark = st.builds(
    lambda r, t, linked: marks(r, t, linked),
    st.lists(rule, max_size=3),
    st.lists(st.sampled_from([("t1", "Chased"), ("t2", "Too big")]), max_size=2),
    st.booleans(),
)
net = st.decimals(min_value=-5000, max_value=5000, places=4, allow_nan=False)


@settings(max_examples=150, deadline=None)
@given(st.lists(st.tuples(mark, net.map(made)), max_size=40))
def test_broken_and_clean_and_the_plan_groups_are_every_trade(trades):
    shown = mistakes(trades)
    total = sum((t.net_cents for _, t in trades), D(0))
    for name in ("overall", "plans"):
        assert sum(r["trades"] for r in shown[name]) == len(trades), name
        assert sum((D(r["net"]) for r in shown[name]), D(0)) == total, name
    broken = sum(1 for m, _ in trades if m.rules)
    assert by(shown["overall"])["broken"]["trades"] == broken
