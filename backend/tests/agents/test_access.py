"""Task 2: a key is a second way in; anything else is refused and changes nothing."""

import logging

from tests.agents.conftest import agent_client, make_key


def test_a_key_reads_as_its_owner(agent, api):
    assert agent.get("/api/trades").json() == api.get("/api/trades").json()


def test_refused_keys(live_settings, api):
    make_key(api, live_settings)
    for header in ("Bearer tj_" + "a" * 43, "Bearer", "Basic abc", "tj_x"):
        response = agent_client(live_settings, "x").get(
            "/api/trades", headers={"authorization": header}
        )
        assert response.status_code == 401, header
        assert response.json()["detail"] == "A valid agent key is needed."


def test_a_key_in_the_address_is_refused(live_settings, api, client):
    _, key = make_key(api, live_settings)
    assert client.get(f"/api/trades?key={key}").status_code == 400
    assert client.get(f"/api/trades?anything={key}").status_code == 400


def test_a_web_page_cannot_use_a_key(live_settings, api):
    _, key = make_key(api, live_settings)
    page = agent_client(live_settings, key, origin="http://127.0.0.1")
    assert page.get("/api/trades").status_code == 403
    other = agent_client(live_settings, key, origin="https://elsewhere.example")
    assert other.post("/api/watchlist", json={"symbol": "AAA"}).status_code == 403


def test_another_host_is_refused(agent):
    assert agent.get("/api/trades", headers={"host": "elsewhere.example"}).status_code == 400


def test_the_key_is_never_logged_or_echoed(live_settings, api, caplog):
    _, key = make_key(api, live_settings)
    caplog.set_level(logging.DEBUG)
    agent = agent_client(live_settings, key)
    answers = [
        agent.get("/api/trades"),
        agent.post("/api/fills", json={}),
        agent.post("/api/plans", json={"bad": key}),
        agent_client(live_settings, key + "x").get("/api/trades"),
    ]
    for answer in answers:
        assert key not in answer.text
    assert key not in caplog.text


def test_a_key_in_the_address_of_a_public_route_is_refused(client):
    assert client.get("/api/health?key=tj_x").status_code == 400
