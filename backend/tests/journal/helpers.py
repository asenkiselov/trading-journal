"""Calls to the API used by several test files."""


def body(side, quantity, price, day=4, **more):
    return {
        "broker": "test",
        "account": "A1",
        "symbol": "AAA",
        "side": side,
        "quantity": str(quantity),
        "price": str(price),
        "executedAt": f"2024-03-{day:02d}T15:00:00Z",
        **more,
    }


def add(api, *args, **more):
    response = api.post("/api/fills", json=body(*args, **more))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def trades(api, **params):
    return api.get("/api/trades", params=params).json()["items"]


def detail(api, trade_id):
    return api.get(f"/api/trades/{trade_id}").json()
