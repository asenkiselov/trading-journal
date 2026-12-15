import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.journal.conftest import ORIGIN, ann, api, other_api  # noqa: F401 - shared fixtures
from tests.plans.helpers import value  # noqa: F401
from tests.sync.conftest import connection  # noqa: F401


@pytest.fixture
def live_settings(live_settings, tmp_path):
    # keys are written to a file store in tests, never to the Keychain
    return live_settings.model_copy(update={"secrets_dir": tmp_path / "secrets"})


def make_key(api, settings, name="desk"):  # noqa: F811
    response = api.post("/api/agent-keys", json={"name": name})
    assert response.status_code == 201, response.text
    view = response.json()
    file = view["item"].removeprefix("trading-journal-")
    return view, (settings.secrets_dir / file).read_text().strip()


def agent_client(settings, key, **headers):
    # an agent is not a browser: it sends no Origin
    sent = {"authorization": f"Bearer {key}"} | headers
    return TestClient(create_app(settings), base_url=ORIGIN, headers=sent)


@pytest.fixture
def agent(api, live_settings):  # noqa: F811
    _, key = make_key(api, live_settings)
    return agent_client(live_settings, key)
