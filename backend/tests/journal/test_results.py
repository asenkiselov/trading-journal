"""TRD-P0-005, 007 and 008: results, fees, R and the review flag."""

from factories import D, fee, fill, stop

from app.journal.grouping import group
from app.journal.results import assign_borrow_fees, cents, evaluate


def one(fills, stops=None, **kwargs):
    (trade,) = group(fills)[0]
    keys = [t.key for t in trade.tranches]
    given = {
        key: [s] if not isinstance(s, list) else s
        for key, s in zip(keys, stops or [], strict=False)
    }
    return evaluate(trade, given, **kwargs)


def long_trade():
    return [
        fill("buy", 10, "50", 0, commission="1"),
        fill("sell", 4, "56", 2, commission="0.4"),
        fill("sell", 6, "55", 5, commission="0.6"),
    ]


def test_formulas_for_a_closed_long():
    r = one(long_trade(), [stop("47")], has_setup=True)
    assert (r.gross, r.fees, r.net) == (D(54), D(2), D(52))
    assert (r.risk, r.r) == (D(30), D(52) / D(30))
    assert (r.result, r.hold_days, r.needs_review) == ("win", 5, False)
    assert r.pnl_percent == D(54) / D(500)
    assert (r.avg_entry, r.avg_exit) == (D(50), D("55.4"))


def test_a_short_makes_money_when_the_price_falls():
    r = one([fill("sell", 5, 40), fill("buy", 5, 30, 1)], [stop("44")], has_setup=True)
    assert (r.gross, r.risk, r.r, r.result) == (D(50), D(20), D("2.5"), "win")


def test_loss_break_even_and_open():
    assert one([fill("buy", 1, 10), fill("sell", 1, 9, 1)]).result == "loss"
    assert one([fill("buy", 1, 10), fill("sell", 1, 10, 1)]).result == "be"
    r = one([fill("buy", 2, 10, commission="1"), fill("sell", 1, 12, 1)], [stop(9)], has_setup=True)
    assert (r.result, r.r, r.hold_days, r.net) == ("open", None, None, D(1))


def test_an_exit_commission_is_shared_by_the_shares_it_closed():
    r = one(
        [
            fill("buy", 1, 10, 0, commission="0.1", order="o1"),
            fill("buy", 3, 12, 1, commission="0.3", order="o2"),
            fill("sell", 4, 15, 2, commission="1"),
        ]
    )
    assert [t.fees for t in r.tranches] == [D("0.35"), D("1.05")]
    assert sum(t.net for t in r.tranches) == r.net


def test_stop_history():
    moves = [stop(47), stop(48, "move", 1), stop(49, "move", 2)]
    r = one(long_trade(), [moves], has_setup=True)
    assert (r.tranches[0].original_stop, r.tranches[0].current_stop) == (D(47), D(49))
    corrected = one(long_trade(), [moves + [stop(46, "correction", 3)]], has_setup=True)
    assert (corrected.tranches[0].original_stop, corrected.risk) == (D(46), D(40))
    assert corrected.tranches[0].current_stop == D(49)


def test_needs_review_and_r():
    assert one(long_trade(), [stop(47)]).needs_review  # no setup
    assert not one(long_trade(), [stop(47)], no_plan=True).needs_review
    assert one(long_trade(), has_setup=True).needs_review  # no stop
    unconfirmed = one(long_trade(), [stop(47, confirmed=False)], has_setup=True)
    assert unconfirmed.needs_review and unconfirmed.r is None and unconfirmed.net == D(52)
    estimated = one(long_trade(), [stop(47, estimated=True)], has_setup=True)
    assert not estimated.needs_review and estimated.r is None
    assert one(long_trade(), [stop(47)], has_setup=True, conflict=True).needs_review


def test_a_stop_on_the_wrong_side_is_an_error_without_r():
    r = one(long_trade(), [stop(51)], has_setup=True)
    assert "below" in r.error and r.r is None and r.risk is None and r.needs_review


def test_borrow_fees_go_to_the_short_open_that_day():
    found = group(
        [
            fill("sell", 1, 10, 0, order="o1"),
            fill("sell", 3, 10, 0.01, order="o2"),
            fill("buy", 4, 9, 2),
        ]
    )[0]
    shares, unassigned = assign_borrow_fees(
        found, [fee("0.8", day=1), fee("5", day=9), fee("7", day=1, symbol="BBB")]
    )
    assert shares == {(0, "o1"): D("0.2"), (0, "o2"): D("0.6")}
    assert [f.amount for f in unassigned] == [D(5), D(7)]
    r = evaluate(found[0], {}, borrow={"o1": D("0.2"), "o2": D("0.6")})
    assert r.fees == D("0.8") and r.net == D("3.2")


def test_longs_pay_no_borrow_fee():
    found = group([fill("buy", 1, 10)])[0]
    assert assign_borrow_fees(found, [fee("1")])[0] == {}


def test_rounded_tranches_add_up_to_the_rounded_trade():
    values = [D("0.005"), D("0.005"), D("0.005")]
    assert cents(values) == [D("0.01"), D("0.01"), D("0.00")]
    assert cents([D("-1.005"), D("2.00")]) == [D("-1.00"), D("2.00")]


def test_the_correction_entered_last_wins_whatever_its_time():
    history = [stop(47), stop(46, "correction", 5), stop(45, "correction", 4)]
    r = one(long_trade(), [history], has_setup=True)
    assert r.tranches[0].original_stop == D(45)


def assigned(fills, *fees):
    trades = group(fills)[0]
    shares, unassigned = assign_borrow_fees(trades, fees)
    per_trade = {}
    for (index, _), amount in shares.items():
        opened = trades[index].opened_at
        per_trade[opened] = per_trade.get(opened, D(0)) + amount
    return [per_trade[k] for k in sorted(per_trade)], [f.fee_date.day for f in unassigned]


def test_borrow_runs_on_until_the_buy_back_settles():
    # sold on Monday 4 March, bought back on Friday the 8th, which settles after the weekend
    short = [fill("sell", 10, 50, 0), fill("buy", 10, 45, 4)]
    fees = [fee("1", day=n) for n in (1, 5, 6, 7)]
    assert assigned(short, *fees) == ([D(4)], [])
    assert assigned(short, fee("1", day=9)) == ([], [13])  # long after: not this short


def test_an_open_short_takes_the_fee_before_one_just_closed():
    fills = [fill("sell", 10, 50, 0), fill("buy", 10, 45, 4), fill("sell", 5, 45, 5)]
    assert assigned(fills, fee("1", day=6)) == ([D(1)], [])
    trades = group(fills)[0]
    ((index, _),) = assign_borrow_fees(trades, [fee("1", day=6)])[0]
    assert trades[index].is_open


def test_a_bought_position_never_takes_a_borrow_fee():
    long = [fill("buy", 10, 50, 0), fill("sell", 10, 45, 4)]
    assert assigned(long, fee("1", day=5)) == ([], [9])
