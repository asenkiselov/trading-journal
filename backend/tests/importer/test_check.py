"""Task 1 (10a): the workbook's own monthly totals against the app's (spec 6 §10; D10a-1, 2).

Made-up rows and trades only.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from app.importer.check import DETAILS, cents, compare
from app.importer.models import ImportRow
from tests.performance.helpers import made

from .factories import row


def check(api, status=200):
    response = api.get("/api/import/check")
    assert response.status_code == status, response.text
    return response.json()


def month(answer, name):
    return next(m for m in answer["months"] if m["month"] == name)


def round_trip(trade, symbol, day, exit_day, exit_price):
    trade(symbol, day=day)
    trade(symbol, side="sell", price=exit_price, day=exit_day)


def test_a_month_that_agrees(api, trade, upload):
    round_trip(trade, "AAA", 4, 6, "60")  # 10 x +10 less 2 commission: +98
    upload([row(net=98)])
    march = month(check(api), "2024-03")
    side = {"trades": 1, "wins": 1, "losses": 0, "breakEven": 0, "net": "98.00"}
    assert march["workbook"] == side and march["app"] == side
    assert march["difference"] == {"trades": 0, "net": "0.00"} and march["agrees"] is True
    assert [march[k] for k in DETAILS] == [[], [], [], []]


def test_every_difference_is_named_in_its_month(api, trade, upload):
    round_trip(trade, "AAA", 4, 6, "60")  # +98, row agrees
    round_trip(trade, "BBB", 11, 13, "45")  # 10 x -5 less 2: -52; the row says -50
    round_trip(trade, "DDD", 18, 19, "51")  # +8, no row
    upload([
        row(),
        row("BBB", day=11, number=2, net=-50),
        row("CCC", day=20, number=3, net=10),  # no trade
    ])  # fmt: skip
    march = month(check(api), "2024-03")
    assert march["workbook"]["net"] == "58.00" and march["app"]["net"] == "54.00"
    assert march["difference"] == {"trades": 0, "net": "-4.00"} and march["agrees"] is False
    (differs,) = march["tradesDiffer"]
    assert (differs["symbol"], differs["workbook"], differs["app"], differs["difference"]) == (
        "BBB", "-50.00", "-52.00", "-2.00",
    )  # fmt: skip
    assert differs["reasons"][0] == "net differs"
    assert [r["number"] for r in march["rowsWithoutTrade"]] == [6]  # the sheet's row
    assert [t["symbol"] for t in march["tradesWithoutRow"]] == ["DDD"]


def test_a_row_and_its_trade_closing_in_different_months(api, trade, upload):
    round_trip(trade, "AAA", 4, 6, "60")
    upload([row(final=datetime(2024, 4, 2))])
    answer = check(api)
    assert month(answer, "2024-03")["workbook"]["trades"] == 0
    assert month(answer, "2024-03")["app"]["trades"] == 1
    assert month(answer, "2024-04")["workbook"]["trades"] == 1
    assert answer["overall"]["difference"]["net"] == "0.00"
    assert answer["overall"]["agrees"] is True and answer["overall"]["tradesDiffer"] == []
    assert [m["month"] for m in answer["months"]] == ["2024-04", "2024-03"]
    for name in ("2024-03", "2024-04"):  # each month that does not agree says why
        found = month(answer, name)
        assert found["agrees"] is False
        assert [t["symbol"] for t in found["tradesDiffer"]] == ["AAA"]


def test_rows_the_app_made_one_trade_of_agree_and_are_listed(api, trade, upload):
    trade()
    trade(quantity="5", day=5)
    trade(side="sell", quantity="15", price="60", day=7)  # 150 less 3 commission: 147
    upload([row(net=98), row(shares=5, day=5, number=2, net=49)])
    march = month(check(api), "2024-03")
    assert (march["workbook"]["trades"], march["app"]["trades"]) == (2, 1)
    assert [m["rows"] for m in march["merged"]] == [2]
    assert march["agrees"] is True


def test_a_cent_from_rounding_each_row_is_named(api, trade, upload):
    trade()
    trade(quantity="5", day=5)
    trade(side="sell", quantity="15", price="60", day=7)
    upload([row(net=98.005), row(shares=5, day=5, number=2, net=48.995)])  # 98.01 + 49.00
    march = month(check(api), "2024-03")
    assert march["difference"]["net"] == "-0.01" and march["agrees"] is False
    (differs,) = march["tradesDiffer"]
    assert differs["difference"] == "-0.01"
    assert differs["reasons"] == ["net differs", "the workbook rounds each row to the cent"]


def test_a_position_open_on_both_sides_is_no_difference(api, trade, upload):
    round_trip(trade, "AAA", 4, 6, "60")
    trade("OPEN", day=12)
    upload([row(net=98), row("OPEN", day=12, number=2, final=None, net=None)])
    answer = check(api)
    assert answer["overall"]["agrees"] is True and answer["overall"]["tradesDiffer"] == []
    assert answer["leftOut"]["open"] == 1


def test_a_trade_still_open_in_the_app_is_named(api, trade, upload):
    trade()
    upload([row(net=98)])
    march = month(check(api), "2024-03")
    assert (march["workbook"]["trades"], march["app"]["trades"]) == (1, 0)
    (differs,) = march["tradesDiffer"]
    assert differs["reasons"] == ["the trade is still open in the app"]
    assert check(api)["overall"]["agrees"] is False


def test_a_final_date_that_is_not_a_date(api, trade, upload):
    round_trip(trade, "AAA", 4, 6, "60")
    upload([row(final="next week")])
    answer = check(api)
    assert answer["leftOut"]["finalDateUnreadable"] == 1
    assert answer["leftOut"]["withoutFinalDate"] == 0
    (differs,) = month(answer, "2024-03")["tradesDiffer"]
    assert differs["reasons"] == ["a workbook row's final date is not a date"]


def test_app_trades_outside_the_workbook_period_are_counted_aside(api, trade, upload):
    round_trip(trade, "AAA", 4, 6, "60")
    round_trip(trade, "DDD", 18, 19, "51")  # March: no row closes in March
    upload([row(final=datetime(2024, 4, 2))])
    answer = check(api)
    assert answer["leftOut"]["appOutsidePeriod"] == 1
    assert answer["overall"]["tradesWithoutRow"] == []


def test_rows_left_out_are_counted(api, trade, upload):
    round_trip(trade, "AAA", 4, 6, "60")
    upload([
        row(),
        row("OPEN", day=12, number=2, final=None, net=None),
        row("NONET", day=13, number=3, net=None),
        row("BAD", day=14, number=4, price=-1),
    ])  # fmt: skip
    left = check(api)["leftOut"]
    assert (left["open"], left["withoutNet"], left["unreadable"]) == (1, 1, 1)
    assert left["withoutFinalDate"] == 0


def test_rows_stored_before_final_dates_were_kept_ask_for_a_new_upload(api, trade, upload, db, ann):
    round_trip(trade, "AAA", 4, 6, "60")
    upload([row()])
    for record in db.query(ImportRow).filter_by(owner_id=ann.id):
        record.data = {k: v for k, v in record.data.items() if k != "final_date"}
    db.commit()
    answer = check(api)
    assert answer["leftOut"]["withoutFinalDate"] == 1
    assert month(answer, "2024-03")["workbook"]["trades"] == 0


def test_nothing_uploaded(api):
    assert check(api)["uploaded"] is False


def test_signed_out(client):
    assert client.get("/api/import/check").status_code == 401


day = st.integers(0, 400).map(lambda n: date(2024, 1, 1) + timedelta(days=n))
net = st.decimals(min_value=-5000, max_value=5000, places=4, allow_nan=False)


@settings(max_examples=150, deadline=None)
@given(st.lists(st.tuples(day, net), max_size=30), st.lists(st.tuples(day, net), max_size=30))
def test_months_add_up_to_the_overall_figures(rows, trades):
    answer = compare([(d, cents(n)) for d, n in rows], [(d, made(n)) for d, n in trades], [])
    for side in ("workbook", "app"):
        total = sum((D(m[side]["net"]) for m in answer["months"]), D(0))
        assert total == D(answer["overall"][side]["net"])
        assert sum(m[side]["trades"] for m in answer["months"]) == answer["overall"][side]["trades"]
