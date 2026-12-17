"""Task 2 (10a): accepting the import report (Phase 10 step 1; D10a-3). Made-up rows only."""

from tests.agents.conftest import agent, live_settings  # noqa: F401 - shared fixtures

from .factories import row


def accept(api, status=201, **body):
    response = api.post("/api/import/accept", json=body)
    assert response.status_code == status, response.text
    return response.json()


def round_trip(trade):
    trade()
    trade(side="sell", price="60", day=6)  # +98


def test_accepting_records_what_the_report_said(api, trade, upload):
    round_trip(trade)
    upload([row(net=98), row("CCC", day=20, number=2, net=10)])  # CCC has no trade
    done = accept(api, note="  checked by hand  ")
    assert (done["workbookNet"], done["appNet"], done["openDifferences"]) == ("108.00", "98.00", 1)
    assert done["note"] == "checked by hand" and done["current"] is True
    assert done["counts"]["workbook"]["trades"] == 2 and done["counts"]["app"]["trades"] == 1
    assert done["acceptedAt"]
    assert api.get("/api/import").json()["acceptance"] == done
    assert api.get("/api/import/check").json()["acceptance"] == done


def test_a_newer_file_makes_the_acceptance_one_for_an_earlier_file(api, trade, upload):
    round_trip(trade)
    upload([row(net=98)])
    first = accept(api)
    upload([row(net=97)])
    assert api.get("/api/import").json()["acceptance"]["current"] is False
    second = accept(api, note="again")
    assert second["current"] is True and second["id"] != first["id"]
    assert second["workbookNet"] == "97.00"


def test_refused_without_an_upload_or_with_a_bad_note(api):
    accept(api, 409)
    assert api.get("/api/import").json().get("acceptance") is None


def test_a_note_too_long_is_refused(api, trade, upload):
    round_trip(trade)
    upload([row(net=98)])
    accept(api, 422, note="x" * 501)


def test_acceptances_cannot_be_changed_or_deleted(api, trade, upload):
    round_trip(trade)
    upload([row(net=98)])
    done = accept(api)
    for method in ("put", "patch", "delete"):
        response = getattr(api, method)(f"/api/import/accept/{done['id']}")
        assert response.status_code in (404, 405)


def test_only_the_owner_and_never_an_agent(api, other_api, trade, upload, agent):  # noqa: F811
    round_trip(trade)
    upload([row(net=98)])
    accept(api)
    assert other_api.get("/api/import").json().get("acceptance") is None
    accept(other_api, 409)
    assert agent.post("/api/import/accept", json={}).status_code == 403
