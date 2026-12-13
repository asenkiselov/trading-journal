"""Worked examples with made-up figures (spec 1 section 8 shows the method)."""

from factories import D, fee, fill, stop

from app.journal.grouping import group
from app.journal.results import assign_borrow_fees, cents, evaluate


def test_single_trade_with_two_partial_exits():
    (trade,) = group(
        [
            fill("buy", 14, "80", 0, commission="1.0713"),
            fill("sell", 7, "86.472857", 3, commission="1"),
            fill("sell", 7, "86.5", 4, commission="1"),
        ]
    )[0]
    r = evaluate(trade, {trade.tranches[0].key: [stop("72")]}, has_setup=True)
    assert cents([r.gross])[0] == D("90.81")
    assert cents([r.net])[0] == D("87.74")
    assert (r.risk, r.r.quantize(D("0.01"))) == (D(112), D("0.78"))


def test_a_winning_entry_and_a_losing_add_are_one_trade():
    (trade,) = group(
        [
            fill("buy", 10, 20, 0, order="entry"),
            fill("buy", 10, 30, 1, order="add"),
            fill("sell", 20, 27, 2),
        ]
    )[0]
    r = evaluate(trade, {"entry": [stop(18)], "add": [stop(28)]}, has_setup=True)
    assert [t.net for t in r.tranches] == [D(70), D(-30)]
    assert (r.net, r.risk, r.r, r.result) == (D(40), D(40), D(1), "win")


def test_short_with_a_borrow_fee_then_a_flip():
    found = group(
        [fill("sell", 4, 50, 0, order="s"), fill("buy", 6, 45, 2, commission="0.6", order="b")]
    )[0]
    shares, unassigned = assign_borrow_fees(found, [fee("0.5", day=1)])
    short = evaluate(found[0], {}, borrow={k: v for (i, k), v in shares.items() if i == 0})
    assert not unassigned and short.net == D(20) - D("0.4") - D("0.5")
    assert (found[1].direction, found[1].open_quantity) == ("long", D(2))
