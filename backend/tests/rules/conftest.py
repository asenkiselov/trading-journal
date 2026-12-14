import pytest

from tests.journal.conftest import ann, api, other_api  # noqa: F401 - shared fixtures
from tests.sync.conftest import connection, ingest  # noqa: F401

BLANK = {
    "riskPerTrade": None,
    "newTradesPerDay": None,
    "openPositions": None,
    "positionsPerSector": None,
    "totalOpenRisk": None,
    "stopDistance": None,
    "positionSize": None,
    "lossPerDay": None,
    "lossPerWeek": None,
    "lossPerMonth": None,
}


@pytest.fixture
def save(api):  # noqa: F811
    """Save both tiers as the screen does, on top of what is stored now."""

    def save(active="drawdown", drawdown=None, normal=None, status=201):
        current = api.get("/api/rules").json()["limits"]
        body = {
            "basedOn": current and current["id"],
            "active": active,
            "drawdown": BLANK | (drawdown or {}),
            "normal": BLANK | (normal or {}),
        }
        response = api.post("/api/rules/limits", json=body)
        assert response.status_code == status, response.text
        return response.json()

    return save
