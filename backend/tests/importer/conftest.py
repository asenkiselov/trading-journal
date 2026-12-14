from itertools import count

import pytest

from tests.journal.conftest import ann, api, other_api  # noqa: F401 - shared sign-in fixtures

from .factories import workbook

_refs = count()


@pytest.fixture
def trade(api):  # noqa: F811
    """Add fills; return the list of trades afterwards."""

    def add(symbol="AAA", side="buy", quantity="10", price="50", day=4, commission="1"):
        body = {
            "broker": "test",
            "account": "A1",
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "price": price,
            "commission": commission,
            "executedAt": f"2024-03-{day:02d}T1{next(_refs) % 10}:00:00+00:00",
            "confirmDuplicate": True,
            "confirmSplit": True,
        }
        response = api.post("/api/fills", json=body)
        assert response.status_code == 201, response.text
        return api.get("/api/trades").json()["items"]

    return add


@pytest.fixture
def upload(api):  # noqa: F811
    def send(rows):
        response = api.post("/api/import/workbook", content=workbook(rows))
        assert response.status_code == 200, response.text
        return response.json()

    return send
