import pytest

from tests.journal.conftest import ann, api, other_api  # noqa: F401 - shared fixtures
from tests.sync.conftest import ingest  # noqa: F401
from tests.sync.fixtures import ACCOUNT, report, statement


@pytest.fixture
def synced(ingest):  # noqa: F811
    """One made-up broker report, as a sync would apply it."""

    def synced(*statements, **content):
        ingest(report(*(statements or [statement(**content)])))

    return synced


@pytest.fixture
def add(api):  # noqa: F811
    def add(kind="deposit", amount="100", day="2024-03-04", status=201, **more):
        body = {"broker": "ibkr", "account": ACCOUNT, "kind": kind, "day": day, "amount": amount}
        response = api.post("/api/account/cash", json=body | more)
        assert response.status_code == status, response.text
        return response.json()

    return add
