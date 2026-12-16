"""Task 5: the connector as Claude Code starts it: a subprocess over stdio, against a real HTTP
server running the app on 127.0.0.1. All texts are made up."""

import json
import socket
import sys
import threading
import time
from pathlib import Path

import anyio
import pytest
import uvicorn
from mcp import Client
from mcp.client.stdio import StdioServerParameters, stdio_client

from app.main import create_app
from tests.research.helpers import BLOCKS, market

BACKEND = Path(__file__).resolve().parents[2]


@pytest.fixture
def served(live_settings, engine):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(create_app(live_settings), host="127.0.0.1", port=port, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(10)


def test_a_desk_agent_uploads_a_market_update_over_stdio(served, keyed, api, tmp_path):
    key = keyed[1]
    errors = tmp_path / "stderr.txt"
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.connector", "--key-command", f"printf {key}", "--url", served],
        cwd=str(BACKEND),
    )

    async def run():
        with errors.open("w") as errlog:
            async with Client(stdio_client(params, errlog=errlog)) as client:
                names = {t.name for t in (await client.list_tools()).tools}
                saved = await client.call_tool(
                    "journal_upload_research", {"upload": market(blocks=BLOCKS)}
                )
                # reaches the app, which refuses it: no such trade for this trader
                forbidden = await client.call_tool(
                    "journal_get_trade", {"trade_id": "00000000-0000-4000-8000-000000000001"}
                )
                return names, saved, forbidden

    names, saved, forbidden = anyio.run(run)
    assert "journal_upload_research" in names and len(names) > 20
    assert not saved.is_error, saved.content
    view = json.loads(saved.content[0].text)
    shown = api.get(f"/api/analyses/{view['id']}").json()
    assert shown["subject"] == "market" and shown["latest"]["author"]
    assert forbidden.is_error and "404" in forbidden.content[0].text
    everything = errors.read_text() + saved.content[0].text + forbidden.content[0].text
    assert key not in everything
