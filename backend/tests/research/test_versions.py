"""Task 2: a key makes versions, a repeated upload saves nothing (API-P0-007, 008; property 5)."""

from app.research.models import AnalysisFile, AnalysisVersion
from tests.research.helpers import PNG, encoded, market, research, upload


def test_the_same_key_adds_a_version_and_keeps_the_first(agent, api, db):
    first = upload(agent, research(key="aaa-setup", files=[encoded(PNG)]))
    second = upload(agent, research(key="aaa-setup", verdict="FAIL", markdown="changed"))
    assert second["id"] == first["id"] and second["versions"] == 2
    versions = api.get(f"/api/analyses/{first['id']}").json()["versions"]
    assert [v["number"] for v in versions] == [2, 1]
    assert versions[1]["markdown"] == "# Made-up\n\nNothing real here."
    assert versions[1]["verdict"] == "CONDITIONAL_PASS" and len(versions[1]["files"]) == 1
    assert versions[0]["files"] == []


def test_no_key_makes_a_new_analysis(agent):
    assert upload(agent, research())["id"] != upload(agent, research(title="other"))["id"]


def test_a_repeated_upload_returns_the_version_and_saves_nothing(agent, db, live_settings):
    body = research(key="k", files=[encoded(PNG)])
    first = upload(agent, body)
    again = upload(agent, body, status=200)
    assert again["repeated"] is True and again["id"] == first["id"] and again["versions"] == 1
    assert db.query(AnalysisVersion).count() == 1 and db.query(AnalysisFile).count() == 1
    assert len(list((live_settings.data_dir / "research").rglob("*.png"))) == 1


def test_a_repeated_upload_without_a_key_is_also_saved_once(agent, db):
    upload(agent, research())
    assert upload(agent, research(), status=200)["repeated"] is True
    assert db.query(AnalysisVersion).count() == 1


def test_a_repeated_market_update_is_saved_once(agent, db):
    upload(agent, market())
    assert upload(agent, market(), status=200)["repeated"] is True
    upload(agent, market(markdown="the day changed"))
    assert db.query(AnalysisVersion).count() == 2


def test_a_key_cannot_move_to_another_ticker_or_kind(agent):
    upload(agent, research(key="k"))
    for change in ({"symbol": "BBB"}, {"type": "news"}):
        response = agent.post("/api/analyses", json=research(key="k", **change))
        assert response.status_code == 409, response.text
    response = agent.post("/api/analyses", json=market(key="k"))
    assert response.status_code == 409


def test_another_owners_key_is_theirs(agent, other_api):
    mine = upload(agent, research(key="k"))
    theirs = upload(other_api, research(key="k"))
    assert mine["id"] != theirs["id"] and theirs["versions"] == 1
