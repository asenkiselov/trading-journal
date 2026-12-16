"""Task 1: every trade figure from one place (PERF-P0-002 to 004; spec 6 §8, D9a-3 to 5)."""

from app.performance.stats import figures, list_totals
from tests.performance.helpers import made


def test_counts_leave_open_trades_out_of_the_closed_figures():
    shown = figures([made(30, r=1.5), made(-10, r=-0.5), made(0, r=0), made(5, is_open=True)])
    assert shown["counts"] == {"closed": 3, "open": 1, "wins": 1, "losses": 1, "breakEven": 1}
    assert shown["net"] == "20.00"


def test_money_rates_and_hold_days():
    trades = [
        made(30, r=1.5, hold=2),
        made(10, r=0.5, hold=4),
        made(-10, r=-0.5, hold=1),
        made(-30, r=-1.5, hold=6),
        made(0, r=0, hold=9),
    ]
    shown = figures(trades)
    assert shown["winRate"] == "0.5"  # break-even is neither (2 of 4)
    assert shown["averageWinner"] == "20.00" and shown["averageLoser"] == "-20.00"
    assert shown["biggestWinner"] == "30.00" and shown["biggestLoser"] == "-30.00"
    assert shown["winLossRatio"] == "1"
    assert shown["profitability"] == "0.5"
    assert shown["expectancy"] == "0.00"  # 0 net over 5 closed
    assert shown["holdDaysWinners"] == "3" and shown["holdDaysLosers"] == "3.5"


def test_r_counts_only_scored_trades_and_says_why_the_rest_are_out():
    trades = [
        made(30, r=1.5),
        made(-10, r=-0.5),
        made(20, needs_review=True),
        made(-5, estimated=True),
        made(5, is_open=True),
    ]
    r = figures(trades)["r"]
    assert r["all"] == {"average": "0.5", "counted": 2, "of": 4}
    assert r["winners"] == {"average": "1.5", "counted": 1, "of": 2}
    assert r["losers"] == {"average": "-0.5", "counted": 1, "of": 2}
    assert r["leftOut"] == {"needsReview": 1, "estimatedStop": 1}


def test_zero_divisors_are_null_not_zero():
    only_wins = figures([made(10, r=1)])
    assert only_wins["winLossRatio"] is None and only_wins["profitability"] is None
    assert only_wins["averageLoser"] is None and only_wins["holdDaysLosers"] is None
    assert only_wins["r"]["losers"] == {"average": None, "counted": 0, "of": 0}
    even = figures([made(0, r=0)])
    assert even["winRate"] is None


def test_nothing_gives_zeros_and_nulls():
    shown = figures([])
    assert shown["counts"] == {"closed": 0, "open": 0, "wins": 0, "losses": 0, "breakEven": 0}
    assert shown["net"] == "0.00"
    for name in (
        "winRate",
        "averageWinner",
        "averageLoser",
        "biggestWinner",
        "biggestLoser",
        "winLossRatio",
        "holdDaysWinners",
        "holdDaysLosers",
        "expectancy",
        "profitability",
    ):
        assert shown[name] is None, name


def test_list_totals_keep_their_shape():
    trades = [made(30), made(10), made(-10), made(0)]
    assert list_totals(trades) == {
        "closed": 4,
        "net": "30.00",
        "winRate": "0.6667",
        "winLossRatio": "2",
    }
    assert list_totals([]) == {"closed": 0, "net": "0.00", "winRate": None, "winLossRatio": None}
