"""Phase 10c Task 4: exit quality from daily bars (PERF-P1-002; D10c-4 to D10c-7). Made up."""

from datetime import date, timedelta
from decimal import Decimal as D

from hypothesis import given
from hypothesis import strategies as st

from app.calendar import trading_days_after
from app.performance.exits import Bar, Held, shown, summary
from app.performance.exits import quality as raw

MON, TUE, WED = date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3)
TENTH = trading_days_after(WED, 10)  # 2026-06-17
LATE = date(2026, 12, 31)


def quality(*args):
    return shown(raw(*args))


def held(direction="long", risk="50", entry="100", exit_price="110"):
    return Held(direction=direction, avg_entry=D(entry), avg_exit=D(exit_price), quantity=D(10),
                risk=risk and D(risk), first=MON, last=WED)  # fmt: skip


def bars(extra=None):
    found = {
        MON: Bar(high=D("105"), low=D("98"), close=D("104")),
        TUE: Bar(high=D("112"), low=D("101"), close=D("108")),
        WED: Bar(high=D("111"), low=D("108"), close=D("110")),
        TENTH: Bar(high=D("116"), low=D("113"), close=D("115")),
    }
    return found | (extra or {})


def test_a_long_trade():
    row = quality(held(), bars(), LATE)
    assert row["best"] == {
        "state": "ok",
        "price": "112",
        "move": "12",
        "percent": "0.12",
        "r": "2.4",
    }
    assert row["worst"] == {
        "state": "ok",
        "price": "98",
        "move": "-2",
        "percent": "-0.02",
        "r": "-0.4",
    }
    # five more after the exit at 110: 5 / 110, and 5 x 10 shares / 50 risk
    assert row["after"] == {
        "state": "ok",
        "price": "115",
        "move": "5",
        "percent": "0.0455",
        "r": "1",
    }
    assert row["splitCheck"] is False


def test_a_short_trade_counts_in_its_own_favour():
    row = quality(held("short", entry="110", exit_price="100"), bars(), LATE)
    assert (row["best"]["price"], row["best"]["move"]) == ("98", "12")
    assert (row["worst"]["price"], row["worst"]["move"]) == ("112", "-2")
    # the price rose to 115 after a short was covered at 100: it went against the trade
    assert (row["after"]["move"], row["after"]["percent"]) == ("-15", "-0.15")


def test_r_only_when_the_trade_counts_for_r():
    row = quality(held(risk=None), bars(), LATE)
    assert row["best"]["r"] is None and row["after"]["r"] is None
    assert row["best"]["move"] == "12"


def test_one_missing_day_is_no_data_for_the_range():
    found = bars()
    del found[TUE]
    row = quality(held(), found, LATE)
    assert row["best"] == row["worst"] == {"state": "no_data"}
    assert row["after"]["state"] == "ok"


def test_after_not_yet_and_after_missing():
    assert quality(held(), bars(), TENTH - timedelta(days=1))["after"] == {"state": "not_yet"}
    found = bars()
    del found[TENTH]
    assert quality(held(), found, LATE)["after"] == {"state": "no_data"}


def test_a_split_looking_bar_is_flagged():
    row = quality(held(), bars({TUE: Bar(high=D("60"), low=D("50"), close=D("55"))}), LATE)
    assert row["splitCheck"] is True


def test_summary_averages_only_trades_with_data():
    found = bars()
    gap = dict(found)
    del gap[TUE]
    early = TENTH - timedelta(days=1)
    rows = [
        raw(held(), found, LATE),
        raw(held(risk=None), found, LATE),
        raw(held(), gap, LATE),
        raw(held(), found, early),
    ]
    found_summary = summary(rows)
    assert found_summary["counts"] == {"trades": 4, "withData": 3, "noData": 1, "notYet": 1}
    assert found_summary["best"] == {
        "percent": "0.12", "r": "2.4", "trades": 3, "withR": 2, "noData": 1, "notYet": 0,
    }  # fmt: skip
    # the trade with a gap while open still has its 10th day
    assert found_summary["after"] == {
        "percent": "0.0455", "r": "1", "trades": 3, "withR": 2, "noData": 0, "notYet": 1,
    }  # fmt: skip


def test_summary_of_nothing():
    assert summary([])["best"] == {
        "percent": None, "r": None, "trades": 0, "withR": 0, "noData": 0, "notYet": 0,
    }  # fmt: skip


def test_averages_are_taken_before_rounding():
    # moves of 1/3 and 2/3 of a unit: rounded first, the average would drift
    found = {MON: Bar(high=D("100.333333"), low=D("100"), close=D("100")),
             TUE: Bar(high=D("100"), low=D("100"), close=D("100")),
             WED: Bar(high=D("100"), low=D("100"), close=D("100"))}  # fmt: skip
    other = dict(found) | {MON: Bar(high=D("100.666667"), low=D("100"), close=D("100"))}
    rows = [raw(held(entry="100"), found, LATE), raw(held(entry="100"), other, LATE)]
    assert summary(rows)["best"]["percent"] == "0.005"


def test_an_exit_today_is_not_yet_not_no_data():
    shown_row = quality(held(), bars(), TUE)  # the session of the exit day has not closed
    assert shown_row["best"] == shown_row["worst"] == shown_row["after"] == {"state": "not_yet"}
    assert summary([raw(held(), bars(), TUE)])["counts"]["noData"] == 0


def test_after_no_data_is_counted():
    found = bars()
    del found[TENTH]
    assert summary([raw(held(), found, LATE)])["counts"] == {
        "trades": 1, "withData": 1, "noData": 1, "notYet": 0,
    }  # fmt: skip


def test_rows_never_share_a_state():
    found = bars()
    del found[TENTH]
    first, second = raw(held(), found, LATE), raw(held(), found, LATE)
    assert first["after"] == second["after"] and first["after"] is not second["after"]


prices = st.decimals(min_value=D("1"), max_value=D("500"), places=2)


@given(st.lists(st.tuples(prices, prices, prices), min_size=3, max_size=3),
       st.sampled_from(["long", "short"]))  # fmt: skip
def test_best_is_never_worse_than_worst_in_the_trades_favour(raw, direction):
    found = {}
    for day, (a, b, c) in zip((MON, TUE, WED), raw, strict=True):
        low, close, high = sorted((a, b, c))
        found[day] = Bar(high=high, low=low, close=close)
    row = quality(held(direction), found, LATE)
    highest = max(b.high for b in found.values())
    lowest = min(b.low for b in found.values())
    best, worst = (highest, lowest) if direction == "long" else (lowest, highest)
    assert D(row["best"]["price"]) == best and D(row["worst"]["price"]) == worst
    sign = 1 if direction == "long" else -1
    assert D(row["best"]["move"]) == sign * (best - D(100))
    assert D(row["worst"]["move"]) == sign * (worst - D(100))
    assert D(row["best"]["move"]) >= D(row["worst"]["move"])
