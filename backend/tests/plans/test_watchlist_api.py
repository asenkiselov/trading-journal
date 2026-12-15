"""PLAN-P0-001: the watchlist, with its history. All tickers and figures are made up."""

ENTRY = {
    "symbol": "aaa",
    "direction": "long",
    "status": "WATCH",
    "pivot": "12.50",
    "alertPrice": "12.40",
    "note": "made-up note",
    "entryDate": "2026-12-01",
}


def add(api, **over):
    response = api.post("/api/watchlist", json=ENTRY | over)
    assert response.status_code == 201, response.text
    return response.json()


def test_signed_out_gets_nothing(client):
    assert client.get("/api/watchlist").status_code == 401
    assert client.post("/api/watchlist", json=ENTRY).status_code == 401


def test_add_and_list(api):
    made = add(api)
    assert made["symbol"] == "AAA"
    assert made["pivot"] == "12.5" and made["alertPrice"] == "12.4"
    listed = api.get("/api/watchlist").json()
    assert [e["id"] for e in listed] == [made["id"]]


def test_only_the_three_statuses(api):
    response = api.post("/api/watchlist", json=ENTRY | {"status": "MAYBE"})
    assert response.status_code == 422
    assert "status" in response.text


def test_prices_are_sent_as_text(api):
    assert api.post("/api/watchlist", json=ENTRY | {"pivot": 12.5}).status_code == 422


def test_every_change_is_kept(api):
    made = add(api)
    changed = api.patch(f"/api/watchlist/{made['id']}", json={"status": "NOT YET"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["status"] == "NOT YET"
    api.patch(f"/api/watchlist/{made['id']}", json={"status": "NO", "note": "made-up other"})
    history = api.get(f"/api/watchlist/{made['id']}/history").json()
    assert [h["new"].get("status") for h in history] == ["NO", "NOT YET", "WATCH"]
    assert history[0]["old"]["status"] == "NOT YET"
    assert history[-1]["old"] is None
    assert history[0]["author"] == "ann"


def test_a_change_that_changes_nothing_is_not_kept(api):
    made = add(api)
    api.patch(f"/api/watchlist/{made['id']}", json={"status": "WATCH"})
    assert len(api.get(f"/api/watchlist/{made['id']}/history").json()) == 1


def test_filter_by_status(api):
    add(api)
    add(api, symbol="BBB", status="NO")
    assert [e["symbol"] for e in api.get("/api/watchlist?status=NO").json()] == ["BBB"]


def test_another_owner_cannot_see_or_change(api, other_api):
    made = add(api)
    assert other_api.get("/api/watchlist").json() == []
    assert other_api.patch(f"/api/watchlist/{made['id']}", json={"status": "NO"}).status_code == 404
    assert other_api.get(f"/api/watchlist/{made['id']}/history").status_code == 404


def test_unknown_fields_are_refused(api):
    assert api.post("/api/watchlist", json=ENTRY | {"createdAt": "x"}).status_code == 422
