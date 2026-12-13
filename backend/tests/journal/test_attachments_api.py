"""TRD-P0-014: screenshots on a trade. The images are a few made-up bytes."""

import pytest
from fastapi.testclient import TestClient
from helpers import add, detail, trades
from sqlalchemy.orm import Session

from app.journal import attachments_api
from app.main import create_app

PNG = b"\x89PNG\r\n\x1a\n" + b"made up"
JPEG = b"\xff\xd8\xff\xe0" + b"made up"
WEBP = b"RIFF\x00\x00\x00\x00WEBPmade up"


@pytest.fixture
def trade(api):
    add(api, "buy", 1, 10)
    return trades(api)[0]["id"]


def upload(api, trade_id, content=PNG, **headers):
    return api.post(f"/api/trades/{trade_id}/attachments", content=content, headers=headers)


def files(live_settings):
    return [p for p in (live_settings.data_dir / "attachments").rglob("*") if p.is_file()]


def pictures(api, trade_id):
    return detail(api, trade_id)["screenshots"]


@pytest.mark.parametrize(
    ("content", "kind", "suffix"),
    [(PNG, "image/png", ".png"), (JPEG, "image/jpeg", ".jpg"), (WEBP, "image/webp", ".webp")],
)
def test_upload_view_and_remove(api, live_settings, trade, content, kind, suffix):
    made = upload(api, trade, content, **{"content-type": "text/html"})
    assert made.status_code == 201
    assert (made.json()["contentType"], made.json()["size"]) == (kind, len(content))
    (stored,) = files(live_settings)
    assert stored.suffix == suffix and stored.stat().st_mode & 0o777 == 0o600
    url = f"/api/attachments/{made.json()['id']}"
    shown = api.get(url)
    assert (shown.content, shown.headers["content-type"]) == (content, kind)
    assert shown.headers["x-content-type-options"] == "nosniff"
    assert shown.headers["cache-control"] == "no-store"
    assert pictures(api, trade) == [made.json()]
    assert api.delete(url).status_code == 204
    assert files(live_settings) == [] and pictures(api, trade) == []
    assert api.get(url).status_code == 404


@pytest.mark.parametrize(
    "content",
    [b"", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"<html>", b"GIF89a..", b"RIFF....WAVE"],
)
def test_only_three_kinds_of_image(api, live_settings, trade, content):
    refused = upload(api, trade, content, **{"content-type": "image/png"})
    assert refused.status_code == 415 and pictures(api, trade) == []


def test_too_big_is_refused_while_reading(api, live_settings, trade, monkeypatch):
    monkeypatch.setattr(attachments_api, "MAX_BYTES", len(PNG))
    assert upload(api, trade).status_code == 201
    assert upload(api, trade, PNG + b"x").status_code == 413
    read = []

    def endless():
        for number in range(1000):
            read.append(number)
            yield PNG

    # no length is announced, so only counting while reading can stop it
    assert upload(api, trade, endless()).status_code == 413
    assert len(files(live_settings)) == 1


def test_at_most_twenty_a_trade(api, trade, monkeypatch):
    monkeypatch.setattr(attachments_api, "MAX_PER_TRADE", 2)
    assert [upload(api, trade).status_code for _ in range(3)] == [201, 201, 409]


def test_a_voided_trade_takes_and_loses_nothing(api, trade):
    made = upload(api, trade).json()["id"]
    api.post(f"/api/trades/{trade}/void", json={"reason": "duplicate"})
    assert upload(api, trade).status_code == 409
    assert api.delete(f"/api/attachments/{made}").status_code == 409
    assert api.get(f"/api/attachments/{made}").status_code == 200


def test_only_the_owner_and_only_from_this_site(api, other_api, live_settings, trade):
    made = upload(api, trade).json()["id"]
    url = f"/api/attachments/{made}"
    assert upload(other_api, trade).status_code == 404
    assert other_api.get(url).status_code == 404
    assert other_api.delete(url).status_code == 404
    assert upload(api, trade, origin="https://elsewhere.example").status_code == 403
    stranger = TestClient(
        create_app(live_settings),
        base_url="http://127.0.0.1",
        headers={"origin": "http://127.0.0.1"},
    )
    assert stranger.get(url).status_code == 401
    assert upload(stranger, trade).status_code == 401
    assert len(files(live_settings)) == 1


def test_a_failed_save_leaves_no_file(api, live_settings, trade, monkeypatch):
    def broken(self):
        raise RuntimeError("boom")

    monkeypatch.setattr(Session, "commit", broken)
    with pytest.raises(RuntimeError):
        upload(api, trade)
    assert files(live_settings) == []


def test_a_file_that_cannot_be_deleted_stays_listed(api, live_settings, trade, monkeypatch):
    made = upload(api, trade).json()["id"]

    def broken(self, name):
        raise OSError("disk")

    monkeypatch.setattr(attachments_api.LocalStorage, "delete", broken)
    with pytest.raises(OSError, match="disk"):
        api.delete(f"/api/attachments/{made}")
    assert [p["id"] for p in pictures(api, trade)] == [made]


def test_a_file_gone_from_the_disk_is_not_found(api, live_settings, trade):
    made = upload(api, trade).json()["id"]
    files(live_settings)[0].unlink()
    assert api.get(f"/api/attachments/{made}").status_code == 404
    assert api.delete(f"/api/attachments/{made}").status_code == 204
