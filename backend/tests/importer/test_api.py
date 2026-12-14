"""SYNC-P0-014 to 017: upload, decide, apply, report."""

from .factories import row, workbook


def state(api):
    return api.get("/api/import").json()


def detail(api, symbol="AAA"):
    items = api.get("/api/trades", params={"symbol": symbol}).json()["items"]
    return api.get(f"/api/trades/{items[0]['id']}").json()


def setup_id(api, name="breakout"):
    response = api.post("/api/setups", json={"name": name})
    if response.status_code == 409:
        return next(s["id"] for s in api.get("/api/setups").json()["items"] if s["name"] == name)
    return response.json()["id"]


def apply(api):
    return api.post("/api/import/apply", json={"token": state(api)["preview"]["token"]})


def closed(trade, symbol="AAA", day=4):
    trade(symbol, "buy", day=day)
    trade(symbol, "sell", price="60", day=day + 2)


def test_nothing_is_there_before_an_upload(api):
    assert state(api)["uploaded"] is False


def test_signed_out_and_foreign_pages_are_refused(api, live_settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    stranger = TestClient(create_app(live_settings), base_url="http://127.0.0.1")
    assert stranger.get("/api/import").status_code == 401
    origin = {"origin": "http://evil.example.com"}
    assert api.post("/api/import/workbook", content=b"x", headers=origin).status_code == 403
    assert api.post("/api/import/workbook", content=b"x").status_code == 422
    big = b"x" * (5 * 1024 * 1024 + 1)
    assert api.post("/api/import/workbook", content=big).status_code == 413


def test_preview_changes_nothing_and_apply_writes_it(api, trade, upload):
    closed(trade)
    before = detail(api)
    shown = upload([row()])
    assert shown["rows"][0]["status"] == "matched"
    assert shown["setupTexts"] == [
        {"text": "breakout", "rows": 1, "setupId": None, "noPlan": False, "mapped": False}
    ]
    assert detail(api) == before
    refused = apply(api)
    assert refused.status_code == 409 and "setup" in refused.json()["detail"]
    setup_id(api)  # an existing setup of the same name is chosen by itself
    assert apply(api).status_code == 200
    after = detail(api)
    assert after["setup"]["name"] == "breakout" and after["notes"] == "made-up note"
    assert after["needsReview"] is False and after["rMultiple" if "rMultiple" in after else "r"]
    stop = after["tranches"][0]["stops"][0]
    assert (stop["price"], stop["kind"], stop["author"]) == ("45", "original", "workbook import")
    again = state(api)
    assert again["preview"]["changes"] == 0
    assert again["preview"]["trades"][0]["kept"] == []
    assert apply(api).status_code == 200 and detail(api) == after


def test_what_was_typed_in_the_app_is_kept(api, trade, upload):
    closed(trade)
    mine = detail(api)
    api.patch(f"/api/trades/{mine['id']}", json={"notes": "my words", "noPlan": True})
    api.post(f"/api/tranches/{mine['tranches'][0]['id']}/stops", json={"price": "40"})
    setup_id(api)
    shown = upload([row()])
    assert set(shown["preview"]["trades"][0]["kept"]) == {"stop", "setup", "notes"}
    assert apply(api).status_code == 200
    after = detail(api)
    assert (after["notes"], after["noPlan"], after["setup"]) == ("my words", True, None)
    assert [s["price"] for s in after["tranches"][0]["stops"]] == ["40"]


def test_a_placeholder_stop_counts_in_no_r_until_corrected(api, trade, upload):
    closed(trade)
    setup_id(api)
    upload([row(note="Stop Loss placeholder (10%)")])
    assert apply(api).status_code == 200
    after = detail(api)
    assert after["tranches"][0]["estimated"] and after["r"] is None
    body = {"price": "46", "reason": "found the real one"}
    api.post(f"/api/tranches/{after['tranches'][0]['id']}/stop-corrections", json=body)
    assert detail(api)["r"] is not None


def test_a_stop_on_the_wrong_side_is_reported_not_saved(api, trade, upload):
    closed(trade)
    setup_id(api)
    shown = upload([row(stop=55)])
    assert "below" in shown["preview"]["trades"][0]["problems"][0]
    assert apply(api).status_code == 200
    assert detail(api)["tranches"][0]["stops"] == []


def test_an_adds_row_never_overrides_the_entrys_setup(api, trade, upload):
    trade("AAA", "buy", day=4)
    trade("AAA", "buy", quantity="5", price="55", day=5)
    trade("AAA", "sell", quantity="15", price="60", day=7)
    setup_id(api)
    rows = [
        row(shares=5, day=5, price=55, stop=50, setup="ADD - N/A, none", note="second"),
        row(note="first"),
    ]
    shown = upload(rows)
    added = next(t for t in shown["setupTexts"] if t["text"].startswith("ADD"))
    assert added["noPlan"] and added["mapped"]
    assert apply(api).status_code == 200
    after = detail(api)
    assert after["setup"]["name"] == "breakout" and after["noPlan"] is False
    assert after["notes"] == "first\n\nsecond"
    assert [len(t["stops"]) for t in after["tranches"]] == [1, 1]


def test_links_skips_and_mappings_survive_a_new_upload(api, trade, upload):
    closed(trade)
    closed(trade, "BBB")
    rows = [row(day=9), row("BBB", note="skip me")]
    shown = upload(rows)
    first, second = shown["rows"]
    assert first["status"] == "unmatched"
    ref = next(ref for ref, e in shown["entries"].items() if e["symbol"] == "AAA")
    put = lambda body, id_: api.put(f"/api/import/rows/{id_}", json=body)  # noqa: E731
    assert put({"decision": "link", "entries": [ref]}, first["id"]).status_code == 200
    assert put({"decision": "skip", "note": "  "}, second["id"]).status_code == 422
    assert put({"decision": "skip", "note": "paper trade"}, second["id"]).status_code == 200
    assert put({"decision": "link", "entries": ["no|such|entry"]}, first["id"]).status_code == 422
    mine = setup_id(api, "Mine")
    api.put("/api/import/setup-map", json={"text": "breakout", "setupId": mine})
    again = upload([row(number=7, day=9), row("BBB", note="skip me"), row("CCC")])
    assert [r["status"] for r in again["rows"]] == ["matched", "skipped", "unmatched"]
    assert again["rows"][1]["skipNote"] == "paper trade"
    assert again["setupTexts"][0]["setupId"] == mine


def test_apply_is_refused_if_something_changed_since_the_preview(api, trade, upload):
    closed(trade)
    setup_id(api)
    upload([row()])
    token = state(api)["preview"]["token"]
    mine = detail(api)
    api.patch(f"/api/trades/{mine['id']}", json={"notes": "typed meanwhile"})
    response = api.post("/api/import/apply", json={"token": token})
    assert response.status_code == 409
    assert detail(api)["tranches"][0]["stops"] == []


def test_the_report_explains_each_difference(api, trade, upload):
    closed(trade)  # app: gross 100, fees 2, net 98
    closed(trade, "BBB")
    closed(trade, "CCC")
    closed(trade, "DDD")
    closed(trade, "EEE")  # no row
    setup_id(api)
    report = upload(
        [
            row(),
            row("BBB", commission=12, net=88),
            row("CCC", net=50),
            row("DDD", price=52, net=78),
            row("ZZZ"),
        ]
    )["report"]
    found = {t["symbol"]: t for t in report["trades"]}
    assert (found["AAA"]["difference"], found["AAA"]["reasons"]) == ("0.00", [])
    assert found["BBB"]["difference"] == "10.00"
    assert found["BBB"]["reasons"] == ["commission differs by -10.00"]
    assert found["CCC"]["reasons"] == ["unexplained: the result before costs differs by 48.00"]
    assert found["DDD"]["reasons"] == ["entry price differs: app 50, workbook 52"]
    assert report["counts"] == {"matched": 4, "skipped": 0, "unmatched": 1, "unreadable": 0}
    assert report["matchedAutomatically"] == "0.8"
    assert (report["workbookNet"], report["appNet"]) == ("314.00", "392.00")
    assert [t["symbol"] for t in report["withoutRow"]] == ["EEE"]
    assert report["historyFrom"] is None  # these fills were typed, not synced


def test_another_user_sees_none_of_it(api, trade, upload, other_api):
    closed(trade)
    shown = upload([row()])
    assert state(other_api)["uploaded"] is False
    body = {"decision": "skip", "note": "x"}
    assert other_api.put(f"/api/import/rows/{shown['rows'][0]['id']}", json=body).status_code == 404
    seen = other_api.post("/api/import/workbook", content=workbook([row()])).json()
    assert seen["rows"][0]["status"] == "unmatched" and seen["entries"] == {}
