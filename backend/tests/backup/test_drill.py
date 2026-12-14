"""The whole drill: a reviewed journal comes back with identical answers from the API."""

from fastapi.testclient import TestClient

from app.backup import archive, restore
from app.main import create_app

from .conftest import PASSPHRASE


def signed_in(settings):
    client = TestClient(
        create_app(settings),
        base_url="http://127.0.0.1",
        headers={"origin": "http://127.0.0.1"},
    )
    login = {"username": "ann", "password": "made-up-password-1"}
    assert client.post("/api/sessions", json=login).status_code < 300
    return client


def answers(client):
    listed = client.get("/api/trades").json()
    paths = ["/api/trades", "/api/setups", "/api/exit-reasons", "/api/mistake-tags"]
    paths += [f"/api/trades/{t['id']}" for t in listed["items"]]
    found = {path: client.get(path).json() for path in paths}
    for attachment in found[paths[-1]]["screenshots"]:
        path = f"/api/attachments/{attachment['id']}"
        found[path] = client.get(path).content
    return found


def test_a_reviewed_journal_is_identical_after_restore(
    engine,
    settings,
    journal,
    fresh,
    tmp_path,
):
    api = signed_in(settings)
    (row,) = api.get("/api/trades").json()["items"]
    trade = f"/api/trades/{row['id']}"
    tranche = api.get(trade).json()["tranches"][0]["id"]
    assert api.post(f"/api/tranches/{tranche}/stops", json={"price": "9"}).status_code < 300
    reason = api.get("/api/exit-reasons").json()["items"][0]["id"]
    tag = api.get("/api/mistake-tags").json()["items"][0]["id"]
    review = {"noPlan": True, "exitReasonId": reason, "mistakeTagIds": [tag], "lesson": "wait"}
    assert api.patch(trade, json=review).status_code < 300
    before = answers(api)

    archive.create(engine, settings, PASSPHRASE, tmp_path / "drill.tjbk")
    restore.restore(fresh, tmp_path / "drill.tjbk", PASSPHRASE)

    assert answers(signed_in(fresh)) == before
    assert before[trade]["screenshots"] and before[trade]["lesson"] == "wait" and len(before) == 6
