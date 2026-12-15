from tests.journal.helpers import add


def a_trade(api, price=50, symbol="AAA"):
    add(api, "buy", 10, price, symbol=symbol)
    return api.get(f"/api/trades?symbol={symbol}").json()["items"][0]["id"]


def named(api, path, name="made-up"):
    response = api.post(path, json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def offer(agent, trade, field, value, status=201):
    response = agent.post(
        f"/api/trades/{trade}/agent-entries", json={"field": field, "value": value}
    )
    assert response.status_code == status, response.text
    return response.json()
