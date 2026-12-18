"""TRD-P0-001 to 004 and 016, D-033: fills become trades and tranches."""

import pytest
from factories import D, fill

from app.journal.grouping import group


def trades(*fills):
    return group(list(fills))[0]


def test_one_trade_until_flat_then_a_new_one():
    first, second = trades(
        fill("buy", 10, 100, 0),
        fill("sell", 10, 110, 1),
        fill("buy", 5, 120, 1.1),
    )
    assert (first.is_open, second.is_open) == (False, True)
    assert second.open_quantity == D(5)


def test_accounts_and_symbols_are_separate():
    found = trades(
        fill("buy", 1, 10),
        fill("buy", 1, 10, symbol="BBB"),
        fill("buy", 1, 10, account="A2"),
    )
    assert len(found) == 3


@pytest.mark.parametrize("side,direction", [("buy", "long"), ("sell", "short")])
def test_direction_comes_from_the_opening_fill(side, direction):
    assert trades(fill(side, 1, 10))[0].direction == direction


def test_a_fill_larger_than_the_position_is_split_exactly():
    opening = fill("buy", 3, 100, 0)
    flip = fill("sell", 10, 90, 1, commission="1")
    long, short = trades(opening, flip)
    assert (long.direction, short.direction) == ("long", "short")
    parts = [long.tranches[0].matches[0], short.tranches[0].entries[0]]
    assert [p.quantity for p in parts] == [D(3), D(7)]
    assert parts[0].exit_commission + parts[1].commission == D(1)
    assert (short.opening_fill_id, short.opening_part) == (flip.id, 1)


def test_fills_of_one_order_form_one_tranche_and_a_new_order_is_an_add():
    (trade,) = trades(
        fill("buy", 1, 10, 0, order="o1"),
        fill("buy", 2, 11, 0.01, order="o1"),
        fill("buy", 3, 12, 1, order="o2"),
    )
    assert [t.key for t in trade.tranches] == ["o1", "o2"]
    assert [t.quantity for t in trade.tranches] == [D(3), D(3)]


def test_without_an_order_each_fill_is_its_own_tranche():
    (trade,) = trades(fill("buy", 1, 10, 0), fill("buy", 1, 10, 1))
    assert len(trade.tranches) == 2 and len({t.key for t in trade.tranches}) == 2


def test_an_order_seen_in_two_trades_gets_two_keys():
    first, second = trades(
        fill("buy", 1, 10, 0, order="o1"),
        fill("sell", 1, 11, 1),
        fill("buy", 1, 12, 2, order="o1"),
    )
    assert first.tranches[0].key != second.tranches[0].key


def test_exits_take_the_oldest_shares_first_across_any_number_of_partials():
    (trade,) = trades(
        fill("buy", 2, 10, 0, order="o1"),
        fill("buy", 4, 20, 1, order="o2"),
        *[fill("sell", 1, 30, 2 + n) for n in range(5)],
    )
    first, add = trade.tranches
    assert [m.entry_price for m in first.matches] == [D(10)] * 2
    assert [m.entry_price for m in add.matches] == [D(20)] * 3
    assert (trade.open_quantity, add.open_quantity) == (D(1), D(1))


def test_input_order_does_not_matter():
    fills = [fill("buy", 5, 10, 0), fill("sell", 8, 11, 0), fill("buy", 3, 12, 0)]
    assert group(fills) == group(list(reversed(fills)))


def test_other_instruments_are_not_scored_and_voided_fills_are_ignored():
    fx = fill("buy", 100, "1.1", instrument_type="CASH")
    gone = fill("buy", 1, 10, voided=True)
    found, not_scored = group([fx, gone])
    assert found == [] and not_scored == [fx]


def test_floats_are_refused():
    with pytest.raises(TypeError):
        fill("buy", 1, 10, quantity=1.5)


# Phase 10da Task 1: the trader's grouping choice (TRD-P1-001, D10da-1)


def test_a_choice_puts_fills_of_two_orders_into_one_tranche():
    (trade,) = trades(
        fill("buy", 10, 100, 0, order="o1", group_key="group:a"),
        fill("buy", 5, 104, 1, order="o2", group_key="group:a"),
    )
    (tranche,) = trade.tranches
    assert tranche.key == "group:a" and tranche.quantity == D(15)


def test_a_choice_splits_one_order_into_two_tranches():
    first = fill("buy", 10, 100, 0, order="o1")
    later = fill("buy", 5, 101, 0.1, order="o1", group_key="group:b")
    (trade,) = trades(first, later)
    assert [t.key for t in trade.tranches] == ["o1", "group:b"]
    assert [t.quantity for t in trade.tranches] == [D(10), D(5)]


def test_a_choice_never_changes_a_fill_or_the_trade_figures():
    from dataclasses import replace

    from app.journal.results import evaluate

    plain = [fill("buy", 10, 100, 0, order="o1"), fill("buy", 5, 104, 1, order="o2"),
             fill("sell", 15, 110, 2, commission="1")]  # fmt: skip
    chosen = [replace(plain[0], group_key="group:a"), replace(plain[1], group_key="group:a"),
              plain[2]]  # fmt: skip
    (before,) = trades(*plain)
    (after,) = trades(*chosen)
    assert (len(before.tranches), len(after.tranches)) == (2, 1)
    assert before.fill_ids == after.fill_ids
    assert evaluate(before, {}).net == evaluate(after, {}).net
