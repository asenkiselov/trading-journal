"""Task 2: monthly balances that add up (PERF-P0-006, spec 6 §7.3; D9b-3). Made-up figures."""

from datetime import date, timedelta
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from app.performance.balances import monthly

TODAY = date(2024, 3, 20)
MONTHS = [date(2024, 3, 1), date(2024, 2, 1), date(2024, 1, 1)]


def test_a_month_adds_up_from_its_start_to_its_end():
    values = [(date(2024, 1, 31), D("1000")), (date(2024, 2, 29), D("1400.50"))]
    flows = [(date(2024, 2, 5), D("500")), (date(2024, 2, 20), D("-200"))]
    net = [(date(2024, 2, 12), D("80.25"))]
    feb = monthly(MONTHS, values, flows, net, TODAY)[1]
    assert feb == {
        "month": "2024-02", "start": "1000.00", "end": "1400.50", "endDate": "2024-02-29",
        "tradeNet": "80.25", "deposits": "500.00", "withdrawals": "-200.00", "other": "20.25",
        "notYetValued": None,
    }  # fmt: skip


def test_the_current_month_ends_today_and_follows_on_from_the_last():
    values = [(date(2024, 2, 29), D("1400.50")), (date(2024, 3, 19), D("1500"))]
    rows = monthly(MONTHS, values, [], [], TODAY)
    assert rows[0]["start"] == rows[1]["end"] == "1400.50"
    assert rows[0]["end"] == "1500.00" and rows[0]["other"] == "99.50"


def test_a_missing_start_or_end_gives_nulls_never_zero():
    values = [(date(2024, 2, 10), D("900"))]
    flows = [(date(2024, 2, 1), D("1000"))]
    rows = monthly(MONTHS, values, flows, [], TODAY)
    feb, jan = rows[1], rows[2]
    assert feb["start"] is None and feb["other"] is None and feb["end"] == "900.00"
    assert feb["deposits"] == "1000.00" and feb["withdrawals"] == "0.00"
    assert jan["start"] is None and jan["end"] is None and jan["other"] is None


def test_a_value_after_today_is_not_used():
    values = [(date(2024, 2, 29), D("100")), (date(2024, 3, 25), D("999"))]
    assert monthly(MONTHS, values, [], [], TODAY)[0]["end"] == "100.00"


amount = st.decimals(min_value=-10000, max_value=10000, places=4, allow_nan=False)
day = st.integers(0, 120).map(lambda n: TODAY - timedelta(days=n))


@settings(max_examples=150, deadline=None)
@given(
    st.lists(st.tuples(day, amount.map(abs)), max_size=30),
    st.lists(st.tuples(day, amount), max_size=10),
    st.lists(st.tuples(day, amount), max_size=10),
)
def test_every_month_with_both_balances_adds_up_exactly(values, flows, net):
    months = MONTHS + [date(2023, 12, 1), date(2023, 11, 1)]
    rows = monthly(months, values, flows, net, TODAY)
    for row in rows:
        if row["start"] is None or row["end"] is None:
            assert row["other"] is None
            continue
        parts = ("start", "tradeNet", "deposits", "withdrawals", "other")
        assert D(row["end"]) == sum((D(row[p]) for p in parts), D(0))
    for later, earlier in zip(rows, rows[1:], strict=False):
        assert later["start"] == earlier["end"]
    # everything moved between the first and the last value is counted once
    valued = [r for r in rows if r["start"] is not None and r["end"] is not None]
    if valued:
        known = sorted({d for d, _ in values if d <= TODAY})
        lo = max(d for d in known if d < date.fromisoformat(f"{valued[-1]['month']}-01"))
        hi = date.fromisoformat(valued[0]["endDate"])
        moved = [a for d, a in flows + net if lo < d <= hi]
        shown = sum(
            (D(r[k]) for r in valued for k in ("tradeNet", "deposits", "withdrawals")), D(0)
        )
        assert abs(shown - sum(moved, D(0))) <= D("0.01") * 3 * len(valued)


def test_money_after_the_last_value_waits_for_the_next_one():
    # Saturday 31 August: after Friday's value, so it belongs with September's
    values = [
        (date(2024, 7, 31), D(1000)),
        (date(2024, 8, 30), D(1000)),
        (date(2024, 9, 30), D(1500)),
    ]
    months = [date(2024, 9, 1), date(2024, 8, 1)]
    flows = [(date(2024, 8, 31), D(500))]
    sep, aug = monthly(months, values, flows, [], date(2024, 10, 5))
    assert aug["deposits"] == "0.00" and aug["other"] == "0.00" and aug["endDate"] == "2024-08-30"
    assert sep["deposits"] == "500.00" and sep["other"] == "0.00"


def test_this_month_names_what_the_broker_has_not_valued_yet():
    values = [(date(2024, 2, 29), D(1000)), (date(2024, 3, 19), D(1100))]
    flows = [(date(2024, 3, 20), D(300))]
    trades = [(date(2024, 3, 18), D(100)), (date(2024, 3, 20), D(-40))]
    march = monthly(MONTHS, values, flows, trades, TODAY)[0]
    assert march["deposits"] == "0.00" and march["tradeNet"] == "100.00"
    assert march["other"] == "0.00" and march["notYetValued"] == "260.00"


def test_what_nets_to_nothing_and_months_after_today_name_nothing():
    values = [(date(2024, 2, 29), D(1000)), (date(2024, 3, 19), D(1100))]
    flows = [(date(2024, 3, 20), D(300)), (date(2024, 3, 20), D(-300))]
    april, march = monthly([date(2024, 4, 1), date(2024, 3, 1)], values, flows, [], TODAY)
    assert march["notYetValued"] is None and april["notYetValued"] is None


def test_money_dated_after_today_is_not_counted():
    values = [(date(2024, 2, 29), D(1000)), (date(2024, 3, 20), D(1000))]
    flows = [(date(2024, 3, 25), D(300))]
    march = monthly(MONTHS, values, flows, [], TODAY)[0]
    assert march["deposits"] == "0.00" and march["notYetValued"] is None
