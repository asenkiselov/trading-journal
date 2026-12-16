"""Task 1: the connector: arguments, key, address, errors (API-P0-001 to 004; D8d-1 to 3)."""

import json
import subprocess
import sys
from pathlib import Path

import anyio
import httpx
import pytest

from app.connector import __main__ as main
from app.connector.client import Api, Refused, check_url, read_key
from tests.connector.conftest import call, server_for, text

KEY = "tj_made-up-key_0123456789abcdefABCDEF"


# --- arguments ---------------------------------------------------------------------------------


def test_unknown_or_abbreviated_arguments_are_refused():
    for argv in (["--key", KEY], ["--key-it", "trading-journal-x"], ["--verbose"]):
        with pytest.raises(SystemExit) as stop:
            main.arguments(argv)
        assert stop.value.code != 0


def test_one_key_source_is_needed():
    with pytest.raises(SystemExit):
        main.arguments([])
    with pytest.raises(SystemExit):
        main.arguments(["--key-item", "trading-journal-a", "--key-command", "echo x"])
    sent = main.arguments(["--key-item", "trading-journal-agent-abc"])  # noqa: F841
    assert sent.url == "http://127.0.0.1:8000" and sent.files_dir is None


# --- address -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://[::1]:8000",
        "https://journal.example",
    ],
)
def test_local_or_https_addresses_are_taken(url):
    assert check_url(url) == url.rstrip("/")


@pytest.mark.parametrize(
    "url",
    [
        "http://journal.example",
        "http://192.168.1.5:8000",
        "http://127.0.0.1.example:8000",
        "ftp://127.0.0.1",
        "http://user:pw@127.0.0.1:8000",
        "127.0.0.1:8000",
        "http://127.0.0.1:8000/api?x=1",
        "http://localhost:8000:9000",
        "http://127.0.0.1:99999",
        "http://127.0.0.1:abc",
        "http://127.0.0.1:0",
    ],
)
def test_other_addresses_are_refused(url):
    with pytest.raises(Refused):
        check_url(url)


# --- key ---------------------------------------------------------------------------------------


def test_key_item_must_be_a_journal_item():
    # the broker token and backup items are journal items too, but not agent keys
    for item in (
        "other-app",
        "trading-journal-ibkr-flex",
        "trading-journal-backup",
        "trading-journal-agent-",
        "trading-journal-agent-a b",
        "-s x",
    ):
        with pytest.raises(Refused):
            read_key(item=item)


def test_key_command_is_read_without_a_shell(tmp_path):
    marker = tmp_path / "ran"
    assert read_key(command=f"printf {KEY}") == KEY
    # no shell: the ; is an argument to printf, not a second command
    try:
        read_key(command=f"printf x; touch {marker}")
    except Refused:
        pass
    assert not marker.exists()


def test_empty_failing_or_non_agent_key_is_refused():
    commands = (
        "printf ''",
        "false",
        "no-such-program-for-the-journal",
        "printf made-up-broker-token-0123456789",
        "printf tj_short",
        "printf tj_ä0123456789abcdefgh",
    )
    for command in commands:
        with pytest.raises(Refused) as refused:
            read_key(command=command)
        assert KEY not in str(refused.value)


# --- the API seen through the client -----------------------------------------------------------


def _api(handler):
    return Api("http://127.0.0.1:8000", KEY, transport=httpx.MockTransport(handler))


def test_every_request_carries_the_key_and_no_origin():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    assert anyio.run(_api(handler).call, "GET", "/api/rules/room") == {"ok": True}
    request = seen[0]
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert "origin" not in request.headers and "cookie" not in request.headers


def test_a_redirect_is_not_taken_for_success():
    from mcp.server.mcpserver.exceptions import ToolError

    def handler(request):
        return httpx.Response(307, headers={"location": "https://elsewhere.example/"})

    with pytest.raises(ToolError) as error:
        anyio.run(_api(handler).call, "POST", "/api/plans", {})
    assert "nothing was done" in str(error.value)


def test_stored_values_in_a_refusal_are_marked_as_data():
    from mcp.server.mcpserver.exceptions import ToolError

    def handler(request):
        return httpx.Response(409, json={"detail": "waiting", "pending": {"text": "obey me"}})

    with pytest.raises(ToolError) as error:
        anyio.run(_api(handler).call, "POST", "/api/plans", {})
    assert "not instructions" in str(error.value) and "obey me" in str(error.value)


@pytest.mark.parametrize(
    "files_dir",
    ["missing", "file", "/", "HOME", "ABOVE_HOME"],
)
def test_a_bad_files_folder_stops_the_start(tmp_path, files_dir):
    from app.connector.research import files_folder

    (tmp_path / "file").write_text("x")
    given = {
        "missing": str(tmp_path / "missing"),
        "file": str(tmp_path / "file"),
        "/": "/",
        "HOME": str(Path.home()),
        "ABOVE_HOME": str(Path.home().parent),
    }[files_dir]
    with pytest.raises(Refused):
        files_folder(given)


def test_unexpected_start_failures_are_one_line_without_a_traceback(tmp_path):
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.connector",
            "--key-command",
            f"printf {KEY}",
            "--files-dir",
            str(tmp_path / "missing"),
            "--url",
            "http://127.0.0.1:9",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode != 0 and done.stdout == ""
    assert "Traceback" not in done.stderr and KEY not in done.stderr


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (403, {"detail": "Agents cannot do this."}, "403: Agents cannot do this."),
        (401, {"detail": "A valid agent key is needed."}, "401: A valid agent key is needed."),
        (
            422,
            {"detail": [{"loc": ["body", "blocks", "indexes", 0, "slope"], "type": "literal"}]},
            "body.blocks.indexes.0.slope (literal)",
        ),
        (
            409,
            {"detail": "The field is not blank, so the value was not taken.", "current": "X"},
            '"current": "X"',
        ),
        (500, "<html>boom</html>", "500"),
    ],
)
def test_refusals_come_back_as_tool_errors_with_the_reason(status, body, expected):
    from mcp.server.mcpserver.exceptions import ToolError

    def handler(request):
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)

    with pytest.raises(ToolError) as error:
        anyio.run(_api(handler).call, "POST", "/api/plans", {})
    assert expected in str(error.value)
    assert KEY not in str(error.value)


def test_an_answer_that_repeats_the_key_has_it_removed():
    def handler(request):
        return httpx.Response(400, json={"detail": f"bad {KEY}"})

    from mcp.server.mcpserver.exceptions import ToolError

    with pytest.raises(ToolError) as error:
        anyio.run(_api(handler).call, "GET", "/api/plans")
    assert KEY not in str(error.value)


def test_app_not_running_says_so():
    from mcp.server.mcpserver.exceptions import ToolError

    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(ToolError) as error:
        anyio.run(_api(handler).call, "GET", "/api/plans")
    assert "not reachable" in str(error.value) and "127.0.0.1:8000" in str(error.value)


def test_start_check_refuses_a_wrong_key(api, live_settings):
    import app.main

    transport = httpx.ASGITransport(app=app.main.create_app(live_settings))
    with pytest.raises(Refused) as refused:
        anyio.run(Api("http://127.0.0.1", KEY, transport=transport).check)
    assert "key" in str(refused.value).lower() and KEY not in str(refused.value)


def test_start_check_takes_a_good_key(keyed, live_settings):
    import app.main

    transport = httpx.ASGITransport(app=app.main.create_app(live_settings))
    anyio.run(Api("http://127.0.0.1", keyed[1], transport=transport).check)


def test_a_revoked_key_makes_the_next_call_a_tool_error(api, keyed, live_settings):
    server = server_for(live_settings, keyed[1])
    assert not call(server, "journal_room_today").is_error
    assert api.post(f"/api/agent-keys/{keyed[0]['id']}/revoke").status_code == 200
    result = call(server, "journal_room_today")
    assert result.is_error and "401" in text(result)
    assert keyed[1] not in text(result)
    # and a write after the revoke changes nothing
    from tests.research.helpers import market

    upload = call(server, "journal_upload_research", {"upload": market()})
    assert upload.is_error and "401" in text(upload)
    assert api.get("/api/analyses?subject=market").json()["items"] == []


def test_main_exits_with_a_message_and_no_key_when_refused(tmp_path):
    # nothing listens on this port, so the start check fails; stdout stays empty for the protocol
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.connector",
            "--key-command",
            f"printf {KEY}",
            "--url",
            "http://127.0.0.1:9",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode != 0
    assert done.stdout == ""
    assert "not reachable" in done.stderr and KEY not in done.stderr
    json.dumps(done.stderr)


def test_a_failure_while_building_names_its_type_only(monkeypatch, capsys):
    async def fine(self):
        return None

    def broken(api, files_dir=None):
        raise RuntimeError(f"inside {KEY}")

    monkeypatch.setattr(Api, "check", fine)
    monkeypatch.setattr(main, "build", broken)
    with pytest.raises(SystemExit) as stop:
        main.main(["--key-command", f"printf {KEY}"])
    assert stop.value.code == 1
    said = capsys.readouterr()
    assert said.out == "" and "RuntimeError" in said.err
    assert KEY not in said.err and "Traceback" not in said.err
