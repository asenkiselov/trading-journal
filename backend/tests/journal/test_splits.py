"""Phase 10db Task 3: the stock split helper (SYNC-P1-003; D10db-4). Made-up fills only.

A split on a day adjusts the earlier fills of trades still open at its start: quantity x ratio,
price / ratio, commission unchanged. The fills themselves never change. Stops are listed only.
"""

from decimal import Decimal as D

from sqlalchemy import select

from app.journal.models import FillAdjustment, FillRecord
from tests.journal.helpers import add, detail, trades

SPLIT = {
    "broker": "test",
    "account": "A1",
    "symbol": "AAA",
    "day": "2024-03-10",
    "newShares": 2,
    "oldShares": 1,
}


def preview(api, **over):
    return api.post("/api/splits/preview", json=SPLIT | over)


def confirm(api, fill_ids=None, **over):
    """Confirms what a preview just listed, unless told what to send."""
    if fill_ids is None:
        fill_ids = [f["fillId"] for f in preview(api, **over).json()["fills"]] or [SOME]
    return api.post("/api/splits", json=SPLIT | over | {"fillIds": fill_ids})


SOME = "00000000-0000-0000-0000-000000000001"


def adjustments(db):
    db.expire_all()
    return list(db.scalars(select(FillAdjustment)))


def test_two_for_one(api, db):
    first = add(api, "buy", 10, 50, day=4)
    second = add(api, "buy", 5, "50.25", day=6)
    trade = trades(api)[0]["id"]
    stop = detail(api, trade)["tranches"][0]["id"]
    assert api.post(f"/api/tranches/{stop}/stops", json={"price": "47"}).status_code == 201

    shown = preview(api)
    assert shown.status_code == 200, shown.text
    found = shown.json()
    assert [(f["fillId"], f["quantity"], f["price"]) for f in found["fills"]] == [
        (first, {"before": "10", "after": "20"}, {"before": "50", "after": "25"}),
        (second, {"before": "5", "after": "10"}, {"before": "50.25", "after": "25.125"}),
    ]
    assert found["refused"] == []
    assert [(s["price"], s["kind"]) for s in found["stops"]] == [("47", "original")]
    assert found["reason"] == "Split 2 for 1 on 2024-03-10"
    assert adjustments(db) == []  # a preview creates nothing (SYNC-P1-003)

    done = confirm(api)
    assert done.status_code == 201, done.text
    assert done.json()["fills"] == found["fills"]
    made = {a.fill_id: a for a in adjustments(db)}
    assert {str(k) for k in made} == {first, second}
    assert {a.reason for a in made.values()} == {"Split 2 for 1 on 2024-03-10"}
    assert all(a.commission is None and a.executed_at is None for a in made.values())
    # the fills themselves are as they were
    records = {str(r.id): r for r in db.scalars(select(FillRecord))}
    assert (records[first].quantity, records[first].price) == (D(10), D(50))
    # the trade reads the adjusted fills; the stop is unchanged
    shown = detail(api, trade)
    # two entries (no order id): 10 became 20, 5 became 10
    assert [t["quantity"] for t in shown["tranches"]] == ["20", "10"]
    assert shown["tranches"][0]["stops"][0]["price"] == "47"


def test_one_for_ten(api, db):
    add(api, "buy", 100, "1.5", day=4)
    found = preview(api, newShares=1, oldShares=10).json()
    (fill,) = found["fills"]
    assert (fill["quantity"]["after"], fill["price"]["after"]) == ("10", "15")
    assert found["reason"] == "Split 1 for 10 on 2024-03-10"
    assert confirm(api, newShares=1, oldShares=10).status_code == 201
    (made,) = adjustments(db)
    assert (made.quantity, made.price) == (D(10), D(15))


def test_split_leaves_others_untouched(api, other_api, db):
    add(api, "buy", 10, 50, day=4)  # open at the split: adjusted
    add(api, "buy", 10, 50, day=11)  # after the split day: not
    add(api, "buy", 10, 50, day=4, symbol="BBB")  # another symbol
    add(api, "buy", 10, 50, day=4, account="A2")  # another account
    add(api, "buy", 10, 50, day=2, symbol="CCC")  # a trade closed before the split
    add(api, "sell", 10, 55, day=3, symbol="CCC")
    add(other_api, "buy", 10, 50, day=4)  # someone else's
    for symbol in ("AAA", "CCC"):
        found = preview(api, symbol=symbol).json()
        assert len(found["fills"]) == (1 if symbol == "AAA" else 0), symbol
    assert confirm(api, symbol="CCC").status_code == 409  # nothing to adjust
    assert confirm(api).status_code == 201
    assert len(adjustments(db)) == 1


def test_an_adjusted_fill_is_refused_not_adjusted_twice(api, db):
    fill = add(api, "buy", 10, 50, day=4)
    add(api, "buy", 4, 52, day=5)
    fixed = {"price": "49", "reason": "made-up correction"}
    assert api.post(f"/api/fills/{fill}/adjustments", json=fixed).status_code == 201
    found = preview(api).json()
    assert [r["fillId"] for r in found["refused"]][0] == fill
    assert all("already corrected" in r["why"] for r in found["refused"])
    # the whole trade waits: never old and new prices in one trade
    assert found["fills"] == [] and len(found["refused"]) == 2
    assert confirm(api).status_code == 409
    assert len(adjustments(db)) == 1  # only the trader's correction


def test_bad_values_are_refused(api):
    for over in ({"newShares": 0}, {"oldShares": 1001}, {"newShares": 2, "oldShares": 2},
                 {"day": "1999-01-01"}, {"symbol": ""}):  # fmt: skip
        assert preview(api, **over).status_code == 422, over


def test_a_second_confirm_finds_nothing_to_do(api, db):
    add(api, "buy", 10, 50, day=4)
    assert confirm(api).status_code == 201
    again = preview(api).json()
    assert again["fills"] == [] and len(again["refused"]) == 1
    assert confirm(api).status_code == 409
    assert len(adjustments(db)) == 1


def test_a_fill_that_closed_one_trade_and_opened_another_is_refused(api, db):
    add(api, "buy", 10, 50, day=4)
    flip = add(api, "sell", 30, 55, day=5, confirmSplit=True)  # closes 10, opens a short of 20
    found = preview(api).json()
    assert found["fills"] == [] and [r["fillId"] for r in found["refused"]] == [flip]
    assert "closed before the split" in found["refused"][0]["why"]
    assert adjustments(db) == []


def test_a_split_that_is_not_exact_is_refused(api, db):
    add(api, "buy", 10, 50, day=4)  # 1 for 3: 3.333... shares
    found = preview(api, newShares=1, oldShares=3).json()
    assert found["fills"] == [] and "not exact" in found["refused"][0]["why"]


def test_the_split_day_and_a_short(api, db):
    add(api, "sell", 10, 50, day=4, symbol="SSS")  # a short open across the split
    add(api, "buy", 2, 45, day=10, symbol="SSS")  # on the split day: already in new shares
    found = preview(api, symbol="SSS").json()
    assert [(f["quantity"]["after"], f["price"]["after"]) for f in found["fills"]] == [("20", "25")]
    assert confirm(api, symbol="SSS").status_code == 201
    trade = trades(api, symbol="SSS")[0]["id"]
    assert detail(api, trade)["tranches"][0]["openQuantity"] == "18"


def test_a_confirm_must_match_the_preview(api, db):
    add(api, "buy", 10, 50, day=4)
    listed = [f["fillId"] for f in preview(api).json()["fills"]]
    add(api, "buy", 5, 51, day=5)  # arrived after the preview
    assert confirm(api, fill_ids=listed).status_code == 409
    assert adjustments(db) == []


def test_stops_listed_are_the_old_prices_ones(api, db):
    add(api, "buy", 10, 50, day=4)
    tranche = detail(api, trades(api)[0]["id"])["tranches"][0]["id"]
    sent = api.post(f"/api/tranches/{tranche}/stops", json={"price": "47"})
    assert sent.status_code == 201
    moved = {"price": "24", "at": "2024-03-12T15:00:00Z"}  # the second stop is a move
    assert api.post(f"/api/tranches/{tranche}/stops", json=moved).status_code == 201
    stops = preview(api).json()["stops"]
    # the original is listed (typed now, so flagged); the move after the split day is not
    assert [(s["kind"], s["price"], s["typedAfter"]) for s in stops] == [("original", "47", True)]


def test_a_future_day_is_refused(api):
    assert preview(api, day="2099-01-01").status_code == 422


def test_a_correction_that_moved_a_fill_across_the_day_refuses_the_trade(api, db):
    add(api, "buy", 10, 50, day=4)
    moved = add(api, "buy", 5, 51, day=12)
    fixed = {"executedAt": "2024-03-05T15:00:00Z", "reason": "made-up: typed on the wrong day"}
    assert api.post(f"/api/fills/{moved}/adjustments", json=fixed).status_code == 201
    found = preview(api).json()
    assert found["fills"] == [] and found["refused"]
    assert found["stops"] == []


def test_problems_name_their_field(api):
    same = preview(api, newShares=2, oldShares=2)
    assert same.status_code == 422 and same.json()["detail"][0]["loc"] == ["body", "newShares"]
    late = preview(api, day="2099-01-01")
    assert late.json()["detail"][0]["loc"] == ["body", "day"]
