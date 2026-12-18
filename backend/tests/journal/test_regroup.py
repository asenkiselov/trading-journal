"""Phase 10da Task 2: merge and split entries, and undo (TRD-P1-001; D10da-1 to D10da-4).
Made-up fills; results recalculate, fills never change."""

from tests.agents.conftest import agent, live_settings  # noqa: F401 - fixtures
from tests.journal.helpers import add, detail, trades


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def three_orders(api):
    """A long in three orders: 10 at 50, 5 at 52, 5 at 54."""
    add(api, "buy", 10, 50, day=4, orderRef="o1")
    add(api, "buy", 5, 52, day=5, orderRef="o2")
    add(api, "buy", 5, 54, day=6, orderRef="o3")
    return trades(api)[0]["id"]


def tranche_ids(api, trade):
    return [t["id"] for t in detail(api, trade)["tranches"]]


def stop(api, tranche, price):
    ok(api.post(f"/api/tranches/{tranche}/stops", json={"price": price}), 201)


def merge(api, trade, ids):
    return api.post(f"/api/trades/{trade}/merge", json={"trancheIds": ids})


def split(api, tranche, fill_ids):
    return api.post(f"/api/tranches/{tranche}/split", json={"fillIds": fill_ids})


def test_merge_two_entries_and_the_results_follow(api):
    trade = three_orders(api)
    before = detail(api, trade)
    first, second, third = tranche_ids(api, trade)
    shown = ok(merge(api, trade, [second, third]))
    assert [t["quantity"] for t in shown["tranches"]] == ["10", "10"]
    assert shown["tranches"][1]["avgEntry"] == "53"
    # fills unchanged, the trade the same
    assert shown["fills"] == before["fills"] and shown["quantity"] == before["quantity"]


def test_merge_keeps_a_shared_stop_and_flags_different_ones(api):
    trade = three_orders(api)
    first, second, third = tranche_ids(api, trade)
    stop(api, first, "45")
    stop(api, second, "45")
    stop(api, third, "48")
    same = ok(merge(api, trade, [first, second]))
    assert same["tranches"][0]["originalStop"] == "45" and not (same["conflict"] or {}).get("stops")
    first, third = tranche_ids(api, trade)
    different = ok(merge(api, trade, [first, third]))
    assert different["conflict"]["stops"]


def test_split_puts_the_later_fills_in_a_new_add_without_a_stop(api):
    add(api, "buy", 10, 50, day=4, orderRef="o1")
    add(api, "buy", 5, 52, day=5, orderRef="o1")  # the same order, filled the next day
    trade = trades(api)[0]["id"]
    (entry,) = detail(api, trade)["tranches"]
    stop(api, entry["id"], "45")
    fills = [f["id"] for f in detail(api, trade)["fills"]]
    # naming the first fill splits the same way: the part with the earliest fill keeps the stop
    for named in ([fills[1]], [fills[0]]):
        ok(api.post(f"/api/trades/{trade}/grouping/reset"))
        shown = ok(split(api, entry["id"], named))
        kept, new = shown["tranches"]
        assert (kept["quantity"], new["quantity"]) == ("10", "5")
        assert kept["originalStop"] == "45" and new["originalStop"] is None
        assert kept["id"] == entry["id"] and shown["needsReview"]


def test_refusals_name_the_field(api):
    trade = three_orders(api)
    first, second, _ = tranche_ids(api, trade)
    for refused in (merge(api, trade, [first]), merge(api, trade, [first, first])):
        assert refused.status_code == 422 and "trancheIds" in refused.text
    add(api, "buy", 1, 10, day=4, symbol="BBB")
    other = trades(api, symbol="BBB")[0]["id"]
    elsewhere = tranche_ids(api, other)[0]
    refused = merge(api, trade, [first, elsewhere])
    assert refused.status_code == 422 and "trancheIds" in refused.text
    fills = [f["id"] for f in detail(api, trade)["fills"]]
    # an entry of one fill cannot be split; all, none or another entry's fills are refused
    for refused in (
        split(api, first, [fills[0]]),
        split(api, second, []),
        split(api, second, [fills[0]]),
    ):
        assert refused.status_code == 422 and "fillIds" in refused.text


def test_a_closing_fill_cannot_be_split_off(api):
    add(api, "buy", 10, 50, day=4, orderRef="o1")
    add(api, "buy", 5, 52, day=4, orderRef="o1")
    add(api, "sell", 15, 60, day=6)
    trade = trades(api)[0]["id"]
    (entry,) = detail(api, trade)["tranches"]
    closing = detail(api, trade)["fills"][-1]["id"]
    refused = split(api, entry["id"], [closing])
    assert refused.status_code == 422 and "fillIds" in refused.text


def test_reset_brings_back_the_order_grouping_and_a_rebuild_keeps_choices(api):
    trade = three_orders(api)
    first, second, third = tranche_ids(api, trade)
    ok(merge(api, trade, [second, third]))
    # a later fill rebuilds the position: the choice stays
    add(api, "buy", 1, 55, day=7, orderRef="o4")
    assert len(detail(api, trade)["tranches"]) == 3
    shown = ok(api.post(f"/api/trades/{trade}/grouping/reset"))
    assert len(shown["tranches"]) == 4


def fill_of(api, trade):
    return detail(api, trade)["fills"][0]["id"]


def test_voided_or_another_traders_trade(api, other_api):
    trade = three_orders(api)
    first, second, _ = tranche_ids(api, trade)
    assert merge(other_api, trade, [first, second]).status_code == 404
    assert split(other_api, first, [fill_of(api, trade)]).status_code == 404
    assert other_api.post(f"/api/trades/{trade}/grouping/reset").status_code == 404
    ok(api.post(f"/api/trades/{trade}/void", json={"reason": "made up"}))
    assert merge(api, trade, [first, second]).status_code == 409


def test_an_agent_cannot_regroup(api, agent):  # noqa: F811
    trade = three_orders(api)
    first, second, _ = tranche_ids(api, trade)
    assert (
        agent.post(f"/api/trades/{trade}/merge", json={"trancheIds": [first, second]}).status_code
        == 403
    )
    assert agent.post(f"/api/tranches/{first}/split", json={"fillIds": []}).status_code == 403
    assert agent.post(f"/api/trades/{trade}/grouping/reset").status_code == 403


def test_reset_of_one_trade_keeps_the_next_trades_choice(api):
    """A fill that closes one trade and opens the next belongs to the next one's entries."""
    add(api, "buy", 10, 50, day=4, orderRef="o1")
    add(api, "sell", 15, 55, day=5, orderRef="flip", confirmSplit=True)  # 5 short opened
    add(api, "sell", 5, 56, day=6, orderRef="o3")
    long, short = sorted(trades(api), key=lambda t: t["direction"])
    ok(merge(api, short["id"], tranche_ids(api, short["id"])))
    assert len(detail(api, short["id"])["tranches"]) == 1
    ok(api.post(f"/api/trades/{long['id']}/grouping/reset"))
    assert len(detail(api, short["id"])["tranches"]) == 1


def test_split_after_a_merge_leaves_the_stops_with_the_earliest_fill(api):
    add(api, "buy", 10, 50, day=4, orderRef="o1")
    add(api, "buy", 5, 52, day=5, orderRef="o2")
    add(api, "buy", 5, 53, day=5, orderRef="o2")
    trade = trades(api)[0]["id"]
    first, second = tranche_ids(api, trade)
    stop(api, first, "45")
    stop(api, second, "45")
    ok(merge(api, trade, [first, second]))
    (merged,) = detail(api, trade)["tranches"]
    later = merged["fillIds"][1:]
    shown = ok(split(api, merged["id"], later))
    kept, new = shown["tranches"]
    assert kept["quantity"] == "10" and kept["originalStop"] == "45"
    assert new["quantity"] == "10" and new["originalStop"] is None


def test_each_entry_says_what_its_fills_put_in(api):
    """A reversing fill opens the next trade with only part of its shares (TRD-P1-001)."""
    add(api, "buy", 10, 50, day=4, orderRef="o1")
    add(api, "sell", 15, 55, day=5, orderRef="flip", confirmSplit=True)
    short = next(t for t in trades(api) if t["direction"] == "short")
    (entry,) = detail(api, short["id"])["tranches"]
    assert [e["quantity"] for e in entry["entries"]] == ["5"]
