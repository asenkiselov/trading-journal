"""Spec 4 section 7: rules that hold for any journal."""

import random
from dataclasses import replace
from datetime import date, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from app.rules.evaluate import checks
from app.rules.limits import LimitHistory, Saved
from app.rules.models import TickerBan
from tests.rules.factories import START, facts, fill, stop, tier

LONG_AGO = START - timedelta(days=90)
price = st.integers(20, 80)
limits = st.builds(
    lambda few, percent: tier(
        risk_per_trade=percent, position_size=percent, total_open_risk=percent,
        stop_distance=percent, loss_per_day=percent, loss_per_week=percent,
        loss_per_month=percent, open_positions=few, new_trades_per_day=few,
        positions_per_sector=few,
    ),
    st.sampled_from(["0", "1", "2"]),
    st.sampled_from(["0.0", "0.4", "3.0", "40.0"]),
)  # fmt: skip


@st.composite
def journals(draw):
    """(fills, stops by order): a few tickers over some days, often closed and reopened."""
    fills, stops = [], {}
    for number in range(1, draw(st.integers(1, 9)) + 1):
        order, at = f"o{number}", draw(st.integers(0, 40)) / 4
        fills.append(
            fill(
                draw(st.sampled_from(["buy", "sell"])),
                draw(st.integers(1, 4)),
                draw(price),
                at,
                symbol=draw(st.sampled_from(["AAA", "BBB", "CCC"])),
                order=order,
                number=number,
                commission=str(draw(st.integers(0, 3))),
            )
        )
        stops[order] = [stop(draw(price), at=at)] if draw(st.booleans()) else []
        if stops[order] and draw(st.booleans()):
            stops[order].append(stop(draw(price), "move", at + draw(st.integers(0, 8)) / 4))
    return fills, stops


def judged(found):
    return {str(t.id): checks(found, t) for t in found.trades}


def given_limits(limit_set, *later):
    return LimitHistory([Saved(LONG_AGO, limit_set), *later])


@settings(max_examples=150, deadline=None)
@given(journals(), limits, st.randoms())
def test_property_1_the_same_journal_gives_the_same_results(journal, limit_set, rng: random.Random):
    fills, stops = journal
    more = {"limits": given_limits(limit_set), "sectors": {"AAA": "x", "BBB": "x"}}
    one = judged(facts(fills, stops, **more))
    shuffled = list(fills)
    rng.shuffle(shuffled)
    found = facts(shuffled, stops, **more)
    rows = list(found.trades)  # as the database may give them, in any order
    rng.shuffle(rows)
    assert judged(replace(found, trades=rows)) == one


@settings(max_examples=150, deadline=None)
@given(journals(), limits, limits, st.integers(0, 12))
def test_property_2_a_change_leaves_earlier_results_unchanged(journal, first, second, day):
    fills, stops = journal
    changed = START + timedelta(days=day)
    ban = TickerBan(
        symbol="AAA",
        from_date=date(2024, 3, 1),
        until_date=date(2024, 4, 30),
        saved_at=changed,
        ended_at=None,
    )
    before = judged(facts(fills, stops, limits=given_limits(first)))
    after = judged(
        facts(fills, stops, limits=given_limits(first, Saved(changed, second)), bans=[ban])
    )
    for trade_id, old in before.items():
        # a change counts for what comes after it
        assert [c for c in old if c.at <= changed] == [
            c for c in after[trade_id] if c.at <= changed
        ]


@settings(max_examples=150, deadline=None)
@given(journals(), limits)
def test_property_3_a_missing_input_is_never_a_pass(journal, limit_set):
    fills, stops = journal
    more = {"limits": given_limits(limit_set)}
    needs_value = {"riskPerTrade", "positionSize", "totalOpenRisk", "lossPerDay", "lossPerWeek"}
    for results in judged(facts(fills, stops, value=None, **more)).values():
        assert {c.status for c in results if c.rule in needs_value} == {"cannot_evaluate"}
        assert all(c.missing for c in results if c.status == "cannot_evaluate")
    needs_stop = {"riskPerTrade", "noStop", "stopDistance"}
    for results in judged(facts(fills, {}, **more)).values():
        assert {c.status for c in results if c.rule in needs_stop} == {"cannot_evaluate"}
        assert "ok" not in {c.status for c in results if c.rule == "totalOpenRisk"}
        assert "ok" not in {c.status for c in results if c.rule == "positionsPerSector"}


@settings(max_examples=150, deadline=None)
@given(journals())
def test_property_6_exactly_at_a_limit_is_no_break(journal):
    fills, stops = journal
    names = {
        "riskPerTrade": "risk_per_trade", "positionSize": "position_size",
        "totalOpenRisk": "total_open_risk", "openPositions": "open_positions",
        "newTradesPerDay": "new_trades_per_day", "positionsPerSector": "positions_per_sector",
    }  # fmt: skip
    loose = tier(**dict.fromkeys(names.values(), "1000"))
    more = {"sectors": {"AAA": "x", "BBB": "x", "CCC": "y"}}
    for trade_id, results in judged(
        facts(fills, stops, limits=given_limits(loose), **more)
    ).items():
        for check in results:
            if check.rule not in names or check.status != "ok" or not check.actual:
                continue
            exact = loose.model_copy(update={names[check.rule]: check.actual})
            again = judged(facts(fills, stops, limits=given_limits(exact), **more))[trade_id]
            same = [c for c in again if (c.rule, c.at) == (check.rule, check.at)]
            assert check.actual in [c.actual for c in same if c.status == "ok"]


@settings(max_examples=200, deadline=None)
@given(
    journals(),
    limits,
    st.sampled_from(["buy", "sell"]),
    price,
    st.sampled_from(["AAA", "BBB", "DDD"]),
    st.booleans(),
)
def test_later_events_do_not_change_earlier_results(
    journal, limit_set, side, level, symbol, same_order
):
    """A later fill, also of the same ticker or order, and a later borrow fee."""
    fills, stops = journal
    later = START + timedelta(days=30)
    last = fills[-1]
    order, symbol = (last.order_ref, last.symbol) if same_order else ("late", symbol)
    more = {"limits": given_limits(limit_set), "sectors": {"AAA": "x"}}
    before = judged(facts(fills, stops, **more))
    added = fill(side, 3, level, 30, symbol=symbol, order=order)
    fee = (symbol, date(2024, 4, 2), "50")
    after = judged(facts([*fills, added], stops | {"late": []}, trade_fees=[fee], **more))
    for trade_id, old in before.items():
        new = [c for c in after[trade_id] if c.at < later]
        # an order that goes on filling is judged again; a break it had stays a break
        if same_order:
            new_breaks = {(c.rule, c.tranche) for c in after[trade_id] if c.status == "break"}
            assert {(c.rule, c.tranche) for c in old if c.status == "break"} <= new_breaks
        else:
            assert new == old
