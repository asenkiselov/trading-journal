"""Task 2: fields, files judged by content, limits, all or nothing (API-P0-006, 013, prop. 7)."""

import base64

import pytest

from app.research.models import Analysis, AnalysisFile, AnalysisVersion
from tests.agents.helpers import a_trade
from tests.plans.helpers import PLAN
from tests.research.helpers import JPEG, PDF, PNG, WEBP, encoded, market, research, upload


def _counts(db):
    return [db.query(m).count() for m in (Analysis, AnalysisVersion, AnalysisFile)]


def _stored(live_settings):
    folder = live_settings.data_dir / "research"
    return sorted(p.name for p in folder.rglob("*") if p.is_file()) if folder.exists() else []


def test_an_agent_uploads_research_with_files(agent, api, live_settings, db):
    files = [encoded(PNG), encoded(JPEG, "a.jpg"), encoded(WEBP, "b.webp"), encoded(PDF, "c.pdf")]
    sent = upload(agent, research(files=files))
    assert sent["repeated"] is False
    assert sent["author"].startswith("agent:") and sent["versions"] == 1
    assert sent["symbol"] == "AAA" and sent["subject"] == "ticker"
    assert [f["contentType"] for f in sent["latest"]["files"]] == [
        "image/png", "image/jpeg", "image/webp", "application/pdf",
    ]  # fmt: skip
    assert len(_stored(live_settings)) == 4


def test_the_user_may_upload_too(api):
    assert upload(api, research())["author"] == "ann"


@pytest.mark.parametrize(
    "change",
    [
        {"title": ""},
        {"title": "x" * 201},
        {"markdown": "x" * 200_001},
        {"type": "rumour"},
        {"date": "someday"},
        {"verdict": "x" * 41},
        {"key": "has space"},
        {"key": "x" * 81},
        {"symbol": None},
        {"period": "daily"},  # only for market updates
        {"unknown": 1},
        {"blocks": [1, 2]},
        {"files": [{"name": "a.png"}]},
        {"files": [encoded(PNG)] * 11},
    ],
)
def test_a_bad_field_saves_nothing(agent, db, live_settings, change):
    response = agent.post("/api/analyses", json=research(**change))
    assert response.status_code == 422, response.text
    assert _counts(db) == [0, 0, 0] and _stored(live_settings) == []


@pytest.mark.parametrize(
    "file",
    [
        encoded(b"<html><script>alert(1)</script>", "chart.png"),  # named PNG, but is not
        encoded(b"GIF89a made-up", "a.gif"),
        {"name": "a.png", "data": "not base64!"},
        {"name": "", "data": base64.b64encode(PNG).decode()},
    ],
)
def test_a_file_is_judged_by_its_content(agent, db, live_settings, file):
    # one good file first: it must not be left on disk either
    response = agent.post("/api/analyses", json=research(files=[encoded(PNG), file]))
    assert response.status_code == 422, response.text
    assert _counts(db) == [0, 0, 0] and _stored(live_settings) == []


def test_a_file_over_20_mb_is_refused(agent, db, live_settings):
    big = encoded(PNG + b"0" * (20 * 1024 * 1024))
    response = agent.post("/api/analyses", json=research(files=[big]))
    assert response.status_code == 413
    assert _counts(db) == [0, 0, 0] and _stored(live_settings) == []


def test_a_request_over_60_mb_is_refused_while_read(agent, db):
    body = b'{"markdown": "' + b"x" * (60 * 1024 * 1024 + 1) + b'"}'
    response = agent.post(
        "/api/analyses", content=body, headers={"content-type": "application/json"}
    )
    assert response.status_code == 413
    assert _counts(db) == [0, 0, 0]


def test_links_must_be_to_the_owners_plan_and_trade(agent, api, other_api, db):
    theirs = other_api.post("/api/plans", json=PLAN).json()["id"]
    response = agent.post("/api/analyses", json=research(planId=theirs))
    assert response.status_code == 422 and "plan" in response.text.lower()
    response = agent.post("/api/analyses", json=research(tradeId=theirs))
    assert response.status_code == 422 and "trade" in response.text.lower()
    assert _counts(db) == [0, 0, 0]
    mine = api.post("/api/plans", json=PLAN).json()["id"]
    trade = a_trade(api)
    sent = upload(agent, research(planId=mine, tradeId=trade))
    assert sent["planId"] == mine and sent["tradeId"] == trade


def test_an_unknown_ticker_is_kept_and_marked(agent, api):
    assert upload(agent, research(symbol="ZZZ"))["newTicker"] is True
    a_trade(api)
    assert upload(agent, research(symbol="aaa", title="other"))["newTicker"] is False


def test_a_market_update_gets_its_own_key(agent):
    sent = upload(agent, market())
    assert sent["key"] == "market:weekly:2024-01-05"
    assert sent["type"] == "market" and sent["period"] == "weekly" and sent["symbol"] is None


@pytest.mark.parametrize("change", [{"period": None}, {"symbol": "AAA"}, {"type": "news"}])
def test_a_market_update_needs_a_period_and_no_ticker(agent, db, change):
    response = agent.post("/api/analyses", json=market(**change))
    assert response.status_code == 422, response.text
    assert _counts(db) == [0, 0, 0]


def test_sharing_and_blocks_are_kept_as_sent(agent, api):
    sent = upload(agent, market(shareWithEveryone=True, blocks={"gate": {"status": "RED"}}))
    detail = api.get(f"/api/analyses/{sent['id']}").json()
    assert detail["versions"][0]["shareProposed"] is True
    assert detail["versions"][0]["blocks"] == {"gate": {"status": "RED"}}
    assert detail["shared"] is False  # only the owner shares, in 8bc


def test_signed_out_or_other_site_uploads_are_refused(api, live_settings):
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.journal.conftest import ORIGIN

    stranger = TestClient(create_app(live_settings), base_url=ORIGIN, headers={"origin": ORIGIN})
    assert stranger.post("/api/analyses", json=research()).status_code == 401
    other_site = api.post("/api/analyses", json=research(), headers={"origin": "https://x.test"})
    assert other_site.status_code == 403
