"""CAP-P0-001, 003, 004: cash items added by hand, beside the synced ones."""

from datetime import date, timedelta

from tests.sync.fixtures import cash, value

DEPOSIT = cash("c1", "Deposits/Withdrawals", "100")


def view(api):
    return api.get("/api/account").json()


def mine(api):
    return [i for i in view(api)["items"] if i["source"] == "manual"]


def test_an_item_is_added_edited_and_voided(api, add):
    add(kind="withdrawal", amount="30", note="made up")
    (item,) = mine(api)
    assert (item["kind"], item["amount"], item["currency"], item["note"]) == (
        "withdrawal",
        "-30",
        "USD",
        "made up",
    )
    body = {k: item[k] for k in ("broker", "account", "kind", "day", "currency", "note")}
    assert api.put(f"/api/account/cash/{item['id']}", json=body | {"amount": "40"}).is_success
    assert mine(api)[0]["amount"] == "-40"
    assert api.post(f"/api/account/cash/{item['id']}/void").is_success
    assert (mine(api)[0]["voided"], mine(api)[0]["counted"]) == (True, False)


def test_unusable_items_are_refused(api, add):
    tomorrow = (date.today() + timedelta(days=2)).isoformat()
    for bad in (
        {"amount": "0"},
        {"day": tomorrow},
        {"day": "1900-01-01"},
        {"currency": "XXX"},
        {"kind": "borrow"},
        {"amount": 5},
        {"note": "a\x00"},
    ):
        add(status=422, **bad)


def test_synced_items_are_read_only(api, synced):
    synced(cash=[DEPOSIT], values=[value("100")])
    (item,) = view(api)["items"]
    assert item["source"] == "ibkr" and item["id"] is None


def test_a_look_alike_is_asked_about_and_counted_once_when_the_same(api, add, synced):
    add()
    synced(cash=[DEPOSIT], values=[value("100")])
    (question,) = view(api)["questions"]
    assert [i["counted"] for i in view(api)["items"]] == [True, True]  # until answered
    body = {"reference": question["reference"], "same": True}
    assert api.post(f"/api/account/cash/{question['manualId']}/match", json=body).is_success
    after = view(api)
    assert after["questions"] == []
    assert {i["source"]: i["counted"] for i in after["items"]} == {"ibkr": True, "manual": False}


def test_different_items_both_count_and_are_not_asked_again(api, add, synced):
    add()
    synced(cash=[DEPOSIT], values=[value("100")])
    (question,) = view(api)["questions"]
    body = {"reference": question["reference"], "same": False}
    api.post(f"/api/account/cash/{question['manualId']}/match", json=body)
    synced(cash=[DEPOSIT], values=[value("100")])
    after = view(api)
    assert after["questions"] == []
    assert all(i["counted"] for i in after["items"])


def test_one_synced_item_matches_one_manual_item(api, add, synced):
    add()
    add()
    synced(cash=[DEPOSIT], values=[value("100")])
    first = view(api)["questions"][0]
    body = {"reference": first["reference"], "same": True}
    api.post(f"/api/account/cash/{first['manualId']}/match", json=body)
    after = view(api)
    assert after["questions"] == []
    assert sorted(i["counted"] for i in after["items"]) == [False, True, True]


def test_only_a_real_look_alike_can_be_matched(api, add, synced):
    add(amount="7")
    synced(cash=[DEPOSIT], values=[value("100")])
    item = mine(api)[0]
    body = {"reference": "c1", "same": True}
    assert api.post(f"/api/account/cash/{item['id']}/match", json=body).status_code == 409


def test_another_owner_sees_and_changes_nothing(api, other_api, add, synced):
    add()
    item = mine(api)[0]
    assert view(other_api)["items"] == []
    assert other_api.post(f"/api/account/cash/{item['id']}/void").status_code == 404
