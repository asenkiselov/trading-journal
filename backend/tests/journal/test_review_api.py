"""TRD-P0-014: exit reason, mistake tags and lesson, and the two editable lists."""

import uuid

import pytest
from helpers import add, detail, trades

from app.journal.models import TradeRow

LISTS = ("/api/exit-reasons", "/api/mistake-tags")


def items(api, url):
    return {item["name"]: item["id"] for item in api.get(url).json()["items"]}


def bought(api, symbol="AAA"):
    add(api, "buy", 2, 10, symbol=symbol, day=4)
    return trades(api, symbol=symbol)[0]["id"]


def patch(api, trade_id, **body):
    return api.patch(f"/api/trades/{trade_id}", json=body)


def test_review_fields_are_optional_and_saved_one_by_one(api):
    trade = bought(api)
    before = detail(api, trade)
    assert (before["exitReasonId"], before["mistakeTagIds"], before["lesson"]) == (None, [], "")
    assert before["screenshots"] == [] and not before["changedSinceReview"]
    reason = items(api, "/api/exit-reasons")["sell rule"]
    tags = items(api, "/api/mistake-tags")
    assert patch(api, trade, lesson="wait for the close").status_code == 200
    patch(api, trade, exitReasonId=reason)
    patch(api, trade, mistakeTagIds=[tags["oversized"], tags["chased entry"], tags["oversized"]])
    after = detail(api, trade)
    assert (after["lesson"], after["exitReasonId"], after["exitReason"]) == (
        "wait for the close",
        reason,
        "sell rule",
    )
    assert after["mistakeTags"] == ["chased entry", "oversized"]
    assert sorted(after["mistakeTagIds"]) == sorted([tags["oversized"], tags["chased entry"]])
    assert trades(api)[0]["mistakeTags"] == ["chased entry", "oversized"]
    patch(api, trade, exitReasonId=None, mistakeTagIds=[], lesson="")
    empty = detail(api, trade)
    assert (empty["exitReasonId"], empty["mistakeTagIds"], empty["lesson"]) == (None, [], "")


def test_a_trade_that_changed_since_its_review_says_so(api):
    trade = bought(api)
    add(api, "sell", 1, 12, day=5)
    patch(api, trade, notes="only a note")
    assert not detail(api, trade)["changedSinceReview"]
    patch(api, trade, lesson="hold longer")
    assert not detail(api, trade)["changedSinceReview"]
    fill = detail(api, trade)["fills"][1]["id"]
    api.post(f"/api/fills/{fill}/adjustments", json={"price": "13", "reason": "typo"})
    assert detail(api, trade)["changedSinceReview"] and trades(api)[0]["changedSinceReview"]
    patch(api, trade, lesson="hold longer")  # looked at again
    assert not detail(api, trade)["changedSinceReview"]
    add(api, "sell", 1, 14, day=6)
    assert detail(api, trade)["changedSinceReview"]


def test_a_voided_trade_keeps_its_review_and_takes_no_more(api):
    trade = bought(api)
    patch(api, trade, lesson="typed twice")
    api.post(f"/api/trades/{trade}/void", json={"reason": "duplicate"})
    assert patch(api, trade, lesson="changed").status_code == 409
    assert patch(api, trade, mistakeTagIds=[]).status_code == 409
    after = detail(api, trade)
    assert after["lesson"] == "typed twice" and not after["changedSinceReview"]


@pytest.mark.parametrize(
    ("url", "field"), [(LISTS[0], "exitReasonId"), (LISTS[1], "mistakeTagIds")]
)
def test_the_lists_can_be_edited(api, url, field):
    assert len(items(api, url)) == 4
    created = api.post(url, json={"name": " Mine "}).json()
    assert created["name"] == "Mine"
    assert api.post(url, json={"name": "mine"}).status_code == 409
    assert api.post(url, json={"name": " "}).status_code == 422
    trade = bought(api)
    value = created["id"] if field == "exitReasonId" else [created["id"]]
    assert patch(api, trade, **{field: value}).status_code == 200
    one = f"{url}/{created['id']}"
    assert api.patch(one, json={"name": "Ours"}).json()["name"] == "Ours"
    assert api.delete(one).status_code == 409
    assert api.patch(one, json={"retired": True}).json()["retired"]
    assert patch(api, trade, **{field: value}).status_code == 200  # it has it already
    other = bought(api, "BBB")
    assert patch(api, other, **{field: value}).status_code == 409
    assert not api.patch(one, json={"retired": False}).json()["retired"]
    assert patch(api, trade, **{field: None if field == "exitReasonId" else []}).status_code == 200
    assert api.delete(one).status_code == 204
    assert "Ours" not in items(api, url)


def test_a_removed_starting_entry_stays_removed(api):
    for url in LISTS:
        for entry in items(api, url).values():
            assert api.delete(f"{url}/{entry}").status_code == 204
        assert items(api, url) == {}


def test_another_users_entries_and_trades_are_not_found(api, other_api):
    trade = bought(api)
    theirs = items(other_api, "/api/exit-reasons")["sell rule"]
    tag = items(other_api, "/api/mistake-tags")["oversized"]
    assert patch(api, trade, exitReasonId=theirs).status_code == 404
    assert patch(api, trade, mistakeTagIds=[tag]).status_code == 404
    assert patch(other_api, trade, lesson="x").status_code == 404
    assert api.patch(f"/api/exit-reasons/{theirs}", json={"name": "x"}).status_code == 404
    assert api.delete(f"/api/mistake-tags/{tag}").status_code == 404
    assert detail(api, trade)["exitReasonId"] is None


def test_the_lesson_is_checked(api):
    trade = bought(api)
    for lesson in ("x" * 10001, "a\u0000b", None):
        assert patch(api, trade, lesson=lesson).status_code == 422
    assert patch(api, trade, mistakeTagIds=None).status_code == 422


def test_marking_a_review_as_seen_changes_nothing_in_it(api):
    trade = bought(api)
    add(api, "sell", 1, 12, day=5)
    patch(api, trade, lesson="hold")
    add(api, "sell", 1, 14, day=6)
    before = detail(api, trade)
    assert before["changedSinceReview"]
    assert patch(api, trade, reviewed=True).status_code == 200
    after = detail(api, trade)
    assert not after["changedSinceReview"] and after["lesson"] == "hold"
    assert patch(api, trade, reviewed=False).status_code == 422


def test_a_change_to_the_part_of_a_fill_in_this_trade_is_noticed(api):
    add(api, "buy", 10, 10, day=4)
    add(api, "sell", 15, 12, day=5, confirmSplit=True)
    short = next(t for t in trades(api) if t["direction"] == "short")["id"]
    patch(api, short, lesson="do not flip")
    bought_fill = next(f for f in detail(api, trades(api)[-1]["id"])["fills"] if f["side"] == "buy")
    api.post(
        f"/api/fills/{bought_fill['id']}/adjustments", json={"quantity": "12", "reason": "typo"}
    )
    after = detail(api, short)
    assert after["quantity"] == "3" and after["changedSinceReview"]


def test_a_retired_reason_offered_by_a_disagreement_can_be_chosen(api, db):
    trade = bought(api)
    reasons = items(api, "/api/exit-reasons")
    first, second = reasons["sell rule"], reasons["stopped out"]
    patch(api, trade, exitReasonId=first)
    row = db.get(TradeRow, uuid.UUID(trade))
    row.conflict = {"exitReasonId": [first, second]}
    db.commit()
    api.patch(f"/api/exit-reasons/{second}", json={"retired": True})
    assert patch(api, trade, exitReasonId=second).status_code == 200
    assert detail(api, trade)["conflict"] is None
