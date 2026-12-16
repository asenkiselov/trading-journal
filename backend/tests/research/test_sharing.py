"""Tasks 2 and 3: the owner shares a market update; everyone else reads it and nothing more."""

from app.research.models import AnalysisShare
from tests.agents.conftest import agent_client, make_key
from tests.research.helpers import PNG, encoded, market, research, upload


def share(client, analysis_id, status=200, undo=False):
    response = client.post(f"/api/analyses/{analysis_id}/{'unshare' if undo else 'share'}")
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def test_the_owner_shares_and_stops_sharing(agent, api, db):
    sent = upload(agent, market())
    shown = share(api, sent["id"])
    assert shown["shared"] is True and shown["sharedBy"] == "ann"
    assert db.query(AnalysisShare).one().shared_by == "ann"
    share(api, sent["id"], status=409)  # already shared
    assert share(api, sent["id"], undo=True)["shared"] is False
    assert db.query(AnalysisShare).count() == 0
    share(api, sent["id"], status=409, undo=True)


def test_agents_cannot_share(agent):
    sent = upload(agent, market())
    share(agent, sent["id"], status=403)
    share(agent, sent["id"], status=403, undo=True)


def test_others_and_ticker_research_cannot_be_shared(agent, api, other_api):
    mine = upload(agent, market())
    share(other_api, mine["id"], status=404)
    share(api, upload(agent, research())["id"], status=409)


def test_others_see_a_shared_update_read_only(agent, api, other_api):
    sent = upload(agent, market(files=[encoded(PNG)]))
    assert other_api.get("/api/analyses?subject=market").json()["items"] == []
    share(api, sent["id"])
    found = other_api.get("/api/analyses?subject=market").json()["items"]
    assert [(i["id"], i["sharedBy"], i["mine"]) for i in found] == [(sent["id"], "ann", False)]
    detail = other_api.get(f"/api/analyses/{sent['id']}")
    assert detail.status_code == 200 and detail.json()["mine"] is False
    file = sent["latest"]["files"][0]["id"]
    assert other_api.get(f"/api/analysis-files/{file}").content == PNG
    share(other_api, sent["id"], status=404, undo=True)  # cannot stop it either
    assert api.get("/api/analyses?subject=market").json()["items"][0]["mine"] is True


def test_a_new_version_of_a_shared_update_is_shared_at_once(agent, api, other_api):
    sent = upload(agent, market())
    share(api, sent["id"])
    upload(agent, market(markdown="newer"))
    detail = other_api.get(f"/api/analyses/{sent['id']}").json()
    assert detail["versions"][0]["markdown"] == "newer" and detail["count"] == 2


def test_stopping_hides_it_at_once(agent, api, other_api):
    sent = upload(agent, market(files=[encoded(PNG)]))
    share(api, sent["id"])
    share(api, sent["id"], undo=True)
    assert other_api.get("/api/analyses?subject=market").json()["items"] == []
    assert other_api.get(f"/api/analyses/{sent['id']}").status_code == 404
    file = sent["latest"]["files"][0]["id"]
    assert other_api.get(f"/api/analysis-files/{file}").status_code == 404


def test_nothing_else_of_the_owner_is_seen(agent, api, other_api):
    shared = upload(agent, market())
    share(api, shared["id"])
    private = upload(agent, market(period="daily"))
    ticker = upload(agent, research(files=[encoded(PNG)]))
    paths = [
        "/api/analyses",
        "/api/analyses?symbol=AAA",
        "/api/analyses?type=market",
        "/api/analyses?subject=ticker",
        "/api/analyses?subject=market&period=daily",
    ]
    for path in paths:
        assert other_api.get(path).json()["items"] == [], path
    for hidden in (private, ticker):
        assert other_api.get(f"/api/analyses/{hidden['id']}").status_code == 404
    file = ticker["latest"]["files"][0]["id"]
    assert other_api.get(f"/api/analysis-files/{file}").status_code == 404


def test_another_users_agent_reads_shared_updates(agent, api, other_api, live_settings):
    sent = upload(agent, market())
    share(api, sent["id"])
    _, key = make_key(other_api, live_settings, name="bobs")
    bobs = agent_client(live_settings, key)
    found = bobs.get("/api/analyses?subject=market").json()["items"]
    assert [i["id"] for i in found] == [sent["id"]]
    assert bobs.get(f"/api/analyses/{sent['id']}").status_code == 200


def test_others_see_what_was_shared_not_how_it_was_made(agent, api, other_api):
    sent = upload(agent, market(key="made-up-private-name", shareWithEveryone=True))
    share(api, sent["id"])
    item = other_api.get("/api/analyses?subject=market").json()["items"][0]
    assert item["key"] is None and item["author"] == "ann"
    assert item["latest"]["author"] == "ann"
    detail = other_api.get(f"/api/analyses/{sent['id']}").json()
    assert detail["key"] is None
    assert detail["versions"][0]["author"] == "ann"
    assert detail["versions"][0]["shareProposed"] is False
    own = api.get(f"/api/analyses/{sent['id']}").json()
    assert own["key"] == "made-up-private-name"
    assert own["versions"][0]["author"].startswith("agent:")


def test_the_same_key_by_another_user_stays_their_own(agent, api, other_api):
    sent = upload(agent, market())
    share(api, sent["id"])
    theirs = upload(other_api, market())
    assert theirs["id"] != sent["id"] and theirs["versions"] == 1
    assert api.get(f"/api/analyses/{sent['id']}").json()["count"] == 1


def test_sharing_from_another_site_is_refused(agent, api):
    sent = upload(agent, market())
    response = api.post(f"/api/analyses/{sent['id']}/share", headers={"origin": "https://x.test"})
    assert response.status_code == 403
