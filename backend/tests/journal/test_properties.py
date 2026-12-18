"""Spec 1 section 7: rules that hold for any sequence of fills."""

import random
from decimal import Decimal

from factories import D, fill, stop
from hypothesis import given, settings
from hypothesis import strategies as st

from app.journal.grouping import group
from app.journal.results import cents, evaluate

quantity = st.decimals(min_value=D("0.0001"), max_value=D(500), places=4)
price = st.decimals(min_value=D(1), max_value=D(1000), places=4)
commission = st.decimals(min_value=D(0), max_value=D(20), places=4)


@st.composite
def fill_lists(draw):
    out = []
    for number in range(draw(st.integers(1, 12))):
        # small sizes too, so positions often close exactly and often flip
        size = draw(st.one_of(st.sampled_from([D(1), D(2), D(3)]), quantity))
        out.append(
            fill(
                draw(st.sampled_from(["buy", "sell"])),
                size,
                draw(price),
                draw(st.integers(0, 5)),
                commission=str(draw(commission)),
                # the trader's grouping choice (TRD-P1-001): none, or one of three keys
                group_key=draw(st.sampled_from([None, None, "group:a", "group:b", "group:c"])),
                order=draw(st.sampled_from([None, "o1", "o2"])),
                number=number + 1,
            )
        )
    return out


def parts(trades):
    """Every piece of every fill: (fill id, quantity, commission)."""
    for trade in trades:
        for tranche in trade.tranches:
            for e in tranche.entries:
                yield e.fill_id, e.quantity, e.commission
        exits = {}
        for tranche in trade.tranches:
            for m in tranche.matches:
                q, c = exits.get(m.exit_fill_id, (D(0), D(0)))
                exits[m.exit_fill_id] = (q + m.quantity, c + m.exit_commission)
        for fill_id, (q, c) in exits.items():
            yield fill_id, q, c


def side_total(fills, trades):
    return sum((f.quantity if f.side == "buy" else -f.quantity) for f in fills), sum(
        t.open_quantity if t.direction == "long" else -t.open_quantity for t in trades
    )


def stops_for(trade):
    """A stop safely on the losing side of each tranche."""
    edge = D("0.5") if trade.direction == "long" else D(100000)
    return {t.key: [stop(edge)] for t in trade.tranches}


@settings(max_examples=300, deadline=None)
@given(fill_lists())
def test_property_1_and_2_quantities_add_up_and_closed_means_zero(fills):
    trades = group(fills)[0]
    for trade in trades:
        entered = sum(t.quantity for t in trade.tranches)
        exited = sum(m.quantity for t in trade.tranches for m in t.matches)
        assert entered - exited == trade.open_quantity >= 0
        assert trade.is_open == (trade.open_quantity != 0)
    assert [t.is_open for t in trades[:-1]] == [False] * max(len(trades) - 1, 0)
    bought, held = side_total(fills, trades)
    assert bought == held


@settings(max_examples=300, deadline=None)
@given(fill_lists())
def test_property_3_each_fill_is_used_exactly_once(fills):
    totals = {}
    for fill_id, q, c in parts(group(fills)[0]):
        have = totals.get(fill_id, (D(0), D(0)))
        totals[fill_id] = (have[0] + q, have[1] + c)
    assert totals == {f.id: (f.quantity, f.commission) for f in fills}


@settings(max_examples=300, deadline=None)
@given(fill_lists())
def test_property_4_tranches_add_up_to_the_trade(fills):
    for trade in group(fills)[0]:
        r = evaluate(trade, {})
        assert sum(t.net for t in r.tranches) == r.net
        assert sum(t.net_cents for t in r.tranches) == r.net_cents == cents([r.net])[0]
        if not trade.is_open:
            # independent check: money received minus money paid
            used = [p for p in parts([trade])]
            signed = {f.id: (f.price if f.side == "sell" else -f.price) for f in fills}
            assert r.gross == sum((signed[i] * q for i, q, _ in used), Decimal(0))


@settings(max_examples=300, deadline=None)
@given(fill_lists(), price)
def test_property_5_a_stop_gives_positive_risk_or_an_error(fills, level):
    for trade in group(fills)[0]:
        stops = {t.key: [stop(level)] for t in trade.tranches}
        r = evaluate(trade, stops, has_setup=True)
        for tranche in r.tranches:
            assert (tranche.error is None and tranche.risk > 0) or (
                tranche.risk is None and tranche.r is None
            )


@settings(max_examples=200, deadline=None)
@given(fill_lists(), st.lists(price, min_size=1, max_size=5))
def test_property_6_moves_never_change_the_original_stop(fills, moves):
    for trade in group(fills)[0]:
        stops = stops_for(trade)
        before = evaluate(trade, stops, has_setup=True)
        moved = {
            key: value + [stop(m, "move", n + 1) for n, m in enumerate(moves)]
            for key, value in stops.items()
        }
        after = evaluate(trade, moved, has_setup=True)
        assert [t.original_stop for t in after.tranches] == [
            t.original_stop for t in before.tranches
        ]
        assert after.r == before.r


@settings(max_examples=200, deadline=None)
@given(fill_lists(), st.booleans())
def test_property_7_no_r_when_review_is_needed(fills, has_stop):
    for trade in group(fills)[0]:
        r = evaluate(trade, stops_for(trade) if has_stop else {}, has_setup=False)
        assert r.needs_review and r.r is None and all(t.r is None for t in r.tranches)


@settings(max_examples=200, deadline=None)
@given(fill_lists(), st.randoms())
def test_property_8_same_fills_same_result(fills, rng: random.Random):
    shuffled = list(fills)
    rng.shuffle(shuffled)
    one, two = group(fills)[0], group(shuffled)[0]
    assert one == two
    assert [evaluate(t, stops_for(t), has_setup=True) for t in one] == [
        evaluate(t, stops_for(t), has_setup=True) for t in two
    ]


@settings(max_examples=300, deadline=None)
@given(fill_lists())
def test_property_choices_move_fills_between_tranches_only(fills):
    """TRD-P1-001: results recalculate, fills unchanged; trades are the same with or without."""
    from dataclasses import replace

    plain = [replace(f, group_key=None) for f in fills]
    chosen, without = group(fills)[0], group(plain)[0]
    assert [t.fill_ids for t in chosen] == [t.fill_ids for t in without]
    for a, b in zip(chosen, without, strict=True):
        assert evaluate(a, {}).net == evaluate(b, {}).net
