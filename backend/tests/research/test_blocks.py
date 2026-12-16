"""Task 1: the drawn parts of a market update, checked strictly (D8bc-1)."""

import copy

import pytest

from app.research.models import AnalysisVersion
from tests.research.helpers import BLOCKS, market, research, upload


def _with(path, value):
    """BLOCKS with one value changed, at a path like ("indexes", 0, "slope")."""
    blocks = copy.deepcopy(BLOCKS)
    place = blocks
    for step in path[:-1]:
        place = place[step]
    place[path[-1]] = value
    return blocks


def test_every_part_is_kept_and_distance_worked_out(agent, api):
    sent = upload(agent, market(blocks=BLOCKS))
    kept = api.get(f"/api/analyses/{sent['id']}").json()["versions"][0]["blocks"]
    assert kept["gate"] == BLOCKS["gate"] and kept["state"] == BLOCKS["state"]
    assert [i["distance"] for i in kept["indexes"]] == ["-1.00", "10.00"]
    assert kept["days"][0]["moves"] == [{"symbol": "AAA", "change": "-1.3"}]
    assert kept["sectors"] == BLOCKS["sectors"] and kept["events"] == BLOCKS["events"]


def test_a_part_left_out_is_not_kept(agent, api):
    sent = upload(agent, market(blocks={"gate": {"status": "GREEN"}}))
    assert api.get(f"/api/analyses/{sent['id']}").json()["versions"][0]["blocks"] == {
        "gate": {"status": "GREEN"}
    }


@pytest.mark.parametrize(
    ("path", "value", "where"),
    [
        (("gate", "status"), "PURPLE", ["gate", "status"]),
        (("gate", "colour"), "red", ["gate", "colour"]),
        (("indexes", 0, "slope"), "up", ["indexes", 0, "slope"]),
        (("indexes", 0, "close"), 99, ["indexes", 0, "close"]),  # numbers come as text
        (("indexes", 0, "average50"), "0", ["indexes", 0, "average50"]),
        (("days", 0, "moves"), [], ["days", 0, "moves"]),
        (("sectors", 0, "mark"), "maybe", ["sectors", 0, "mark"]),
        (("events", 0, "what"), "x" * 201, ["events", 0, "what"]),
        (("events", 0, "importance"), "huge", ["events", 0, "importance"]),
        (("events", 0, "date"), "2200-01-01", ["events", 0, "date"]),
        (("days", 0, "date"), "1900-01-01", ["days", 0, "date"]),
        (("state", "distribution"), "LOTS", ["state", "distribution"]),
        (("weather",), {"sunny": True}, ["weather"]),
        (("indexes",), [BLOCKS["indexes"][0]] * 7, ["indexes"]),
        (("sectors",), [BLOCKS["sectors"][0]] * 21, ["sectors"]),
    ],
)
def test_a_wrong_part_is_refused_with_its_path(agent, db, path, value, where):
    response = agent.post("/api/analyses", json=market(blocks=_with(path, value)))
    assert response.status_code == 422, response.text
    assert response.json()["detail"][0]["loc"][: 2 + len(where)] == ["body", "blocks", *where]
    assert db.query(AnalysisVersion).count() == 0


def test_ticker_research_has_no_blocks(agent, db):
    response = agent.post("/api/analyses", json=research(blocks={"gate": {"status": "RED"}}))
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "blocks"]
    assert db.query(AnalysisVersion).count() == 0


def test_a_text_only_update_still_works(agent, api):
    sent = upload(agent, market())
    assert api.get(f"/api/analyses/{sent['id']}").json()["versions"][0]["blocks"] is None


def test_blocks_kept_before_they_were_checked_show_only_their_good_parts(agent, api, db):
    sent = upload(agent, market())
    version = db.query(AnalysisVersion).one()
    version.blocks = {
        "indexes": [{"symbol": "AAA", "close": "x"}],
        "old": 1,
        "gate": {"status": "GREEN"},
    }
    db.commit()
    shown = api.get(f"/api/analyses/{sent['id']}").json()["versions"][0]["blocks"]
    assert shown == {"gate": {"status": "GREEN"}}
    version.blocks = [1, 2]
    db.commit()
    assert api.get(f"/api/analyses/{sent['id']}").json()["versions"][0]["blocks"] is None
