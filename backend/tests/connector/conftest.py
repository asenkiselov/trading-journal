import anyio
import httpx
import pytest
from mcp import Client

from app.connector.client import Api
from app.connector.server import build
from app.main import create_app
from tests.agents.conftest import live_settings, make_key  # noqa: F401 - keys go to a file store
from tests.journal.conftest import ORIGIN, ann, api, other_api  # noqa: F401 - shared fixtures


def server_for(settings, key, files_dir=None):
    """The connector wired to the app in process: same HTTP rules, no network."""
    transport = httpx.ASGITransport(app=create_app(settings))
    return build(Api(ORIGIN, key, transport=transport), files_dir=files_dir)


def call(server, tool, arguments=None):
    async def run():
        async with Client(server) as client:
            return await client.call_tool(tool, arguments or {})

    return anyio.run(run)


def tools(server):
    async def run():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return anyio.run(run)


def text(result):
    return "\n".join(part.text for part in result.content)


@pytest.fixture
def keyed(api, live_settings):  # noqa: F811
    view, key = make_key(api, live_settings)
    return view, key


@pytest.fixture
def connector(keyed, live_settings):  # noqa: F811
    return server_for(live_settings, keyed[1])
