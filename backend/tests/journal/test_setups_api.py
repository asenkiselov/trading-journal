"""TRD-P0-009: the user's own list of setups."""

from helpers import add, trades


def test_add_rename_retire_and_delete(api):
    created = api.post("/api/setups", json={"name": " Breakout "}).json()
    assert created["name"] == "Breakout"
    assert api.post("/api/setups", json={"name": "breakout"}).status_code == 409
    url = f"/api/setups/{created['id']}"
    add(api, "buy", 1, 10)
    trade = trades(api)[0]["id"]
    api.patch(f"/api/trades/{trade}", json={"setupId": created["id"]})
    api.patch(url, json={"name": "Base breakout"})
    assert trades(api)[0]["setup"]["name"] == "Base breakout"
    assert api.delete(url).status_code == 409
    assert api.patch(url, json={"retired": True}).json()["retired"]
    pick = {"setupId": created["id"]}
    assert api.patch(f"/api/trades/{trade}", json=pick).status_code == 200  # it has it already
    add(api, "buy", 1, 10, symbol="BBB")
    other = trades(api, symbol="BBB")[0]["id"]
    assert api.patch(f"/api/trades/{other}", json=pick).status_code == 409
    api.patch(f"/api/trades/{trade}", json={"setupId": None})
    assert api.delete(url).status_code == 204
    assert api.get("/api/setups").json()["items"] == []


def test_names_are_checked(api):
    for name in ("", "   ", "x" * 61, "a\u0000b"):
        assert api.post("/api/setups", json={"name": name}).status_code == 422
