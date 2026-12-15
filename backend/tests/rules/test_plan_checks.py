"""PLAN-P0-009, RUL-P0-014, D-023: no plan, a FAIL plan, and entering too soon. Made up."""

from dataclasses import replace
from datetime import timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.rules import entry
from app.rules.evaluate import checks
from app.rules.facts import PlanFact
from tests.rules.factories import START, facts, fill, trade_of

ONE = [fill("buy", 10, 50, order="o1")]  # first fill at START


def plan(hours_before, verdict="CONDITIONAL_PASS"):
    return PlanFact(verdict=verdict, identified_at=START - timedelta(hours=hours_before))


def with_plan(found, linked):
    mine = trade_of(found)
    found.trades[found.trades.index(mine)] = replace(mine, plan=linked)
    return found, trade_of(found)


def by_rule(found, mine):
    return {c.rule: c for c in checks(found, mine)}


def test_trades_before_the_start_keep_the_setup_rule():
    found = facts(ONE, plans_since=START + timedelta(days=1))
    assert entry.no_plan(found, trade_of(found)).status == "ok"
    found = facts(ONE, no_plan=["AAA"], plans_since=START + timedelta(days=1))
    assert entry.no_plan(found, trade_of(found)).status == "break"


def test_after_the_start_a_trade_without_a_linked_plan_breaks():
    found = facts(ONE, plans_since=START - timedelta(days=1))
    assert entry.no_plan(found, trade_of(found)).status == "break"


def test_after_the_start_a_linked_plan_passes():
    found, mine = with_plan(facts(ONE, plans_since=START - timedelta(days=1)), plan(30))
    assert entry.no_plan(found, mine).status == "ok"


def test_a_fail_plan_breaks():
    found, mine = with_plan(facts(ONE, plans_since=START), plan(30, "FAIL"))
    results = by_rule(found, mine)
    assert results["planFail"].status == "break"
    found, mine = with_plan(facts(ONE, plans_since=START), plan(30))
    assert by_rule(found, mine)["planFail"].status == "ok"


def test_entering_less_than_24_hours_after_the_plan_breaks():
    found, mine = with_plan(facts(ONE, plans_since=START), plan(24 - 1 / 60))
    result = by_rule(found, mine)["planTooSoon"]
    assert result.status == "break"
    assert (result.limit, result.actual) == (24, 23)
    found, mine = with_plan(facts(ONE, plans_since=START), plan(24))
    assert by_rule(found, mine)["planTooSoon"].status == "ok"


def test_without_a_plan_the_plan_checks_say_nothing():
    found = facts(ONE, plans_since=START)
    results = by_rule(found, trade_of(found))
    assert results["planFail"].status == "not_checked"
    assert results["planTooSoon"].status == "not_checked"


def test_no_start_date_keeps_the_old_rule_for_every_trade():
    found = facts(ONE)
    assert found.plans_since is None
    assert entry.no_plan(found, trade_of(found)).status == "ok"


@given(st.integers(-48, 48), st.booleans())
def test_a_new_trade_has_a_plan_or_a_no_plan_break(hours_after_start, linked):
    """Property 5."""
    found = facts(ONE, plans_since=START - timedelta(hours=hours_after_start))
    mine = trade_of(found)
    if linked:
        found, mine = with_plan(found, plan(30))
    result = entry.no_plan(found, mine)
    if START >= found.plans_since:
        assert (result.status == "ok") == linked
        assert (result.status == "break") == (not linked)
