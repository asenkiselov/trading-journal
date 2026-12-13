"""SYNC-P0-002, SYNC-P0-003: the check script fetches a report without leaking the token."""

import stat
import traceback
import urllib.error

import fetch
import pytest

TOKEN = "1234567890" * 2 + "1234"  # fake, built so the public-files check ignores it
OK = (
    b"<FlexStatementResponse><Status>Success</Status><ReferenceCode>999</ReferenceCode>"
    b"<url>https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/GetStatement</url>"
    b"</FlexStatementResponse>"
)
REPORT = b"<FlexQueryResponse><FlexStatements/></FlexQueryResponse>"


def fail(code, msg="x"):
    return (
        f"<FlexStatementResponse><Status>Fail</Status><ErrorCode>{code}</ErrorCode>"
        f"<ErrorMessage>{msg}</ErrorMessage></FlexStatementResponse>"
    ).encode()


def replies(*items):
    seen, queue = [], list(items)

    def get(url):
        seen.append(url)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return get, seen


def test_returns_report_and_sends_version_and_dates():
    get, seen = replies(OK, REPORT)
    assert fetch.fetch(TOKEN, "55", "20240101", "20240301", get=get, sleep=lambda s: None) == REPORT
    assert "v=3" in seen[0] and "fd=20240101" in seen[0] and "td=20240301" in seen[0]
    assert "q=999" in seen[1]


def test_retries_when_not_ready_and_waits_at_least_six_seconds():
    get, _ = replies(OK, fail(1019), REPORT)
    waits = []
    assert fetch.fetch(TOKEN, "55", "20240101", "20240301", get=get, sleep=waits.append) == REPORT
    assert waits and min(waits) >= 6


def test_gives_up_after_bounded_retries():
    get, _ = replies(OK, *[fail(1019)] * 20)
    with pytest.raises(fetch.FlexError):
        fetch.fetch(TOKEN, "55", "20240101", "20240301", get=get, sleep=lambda s: None)


def test_permanent_error_is_not_retried():
    get, seen = replies(fail(1012, "Token has expired."))
    with pytest.raises(fetch.FlexError, match="1012"):
        fetch.fetch(TOKEN, "55", "20240101", "20240301", get=get, sleep=lambda s: None)
    assert len(seen) == 1


@pytest.mark.parametrize(
    "reply",
    [
        urllib.error.URLError(f"cannot reach https://x/?t={TOKEN}"),
        fail(1015, f"bad token {TOKEN}"),
        b"not xml",
    ],
)
def test_token_never_appears_in_errors(reply):
    get, _ = replies(reply)
    with pytest.raises(fetch.FlexError) as info:
        fetch.fetch(TOKEN, "55", "20240101", "20240301", get=get, sleep=lambda s: None)
    printed = "".join(traceback.format_exception(info.value))
    assert TOKEN not in printed


def test_token_is_not_sent_to_an_unexpected_host():
    evil = OK.replace(b"ndcdyn.interactivebrokers.com", b"example.com")
    get, seen = replies(evil, REPORT)
    with pytest.raises(fetch.FlexError):
        fetch.fetch(TOKEN, "55", "20240101", "20240301", get=get, sleep=lambda s: None)
    assert len(seen) == 1


def test_report_is_private_and_outside_the_project(tmp_path):
    path = fetch.save(REPORT, "20240101", "20240301", tmp_path / "spike")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert "Application Support" in str(fetch.OUTPUT_DIR)


def test_token_is_read_from_the_chosen_keychain_account(monkeypatch):
    seen = []

    def run(command, **kwargs):
        seen.append(command)
        return type("R", (), {"returncode": 0, "stdout": TOKEN + "\n"})()

    monkeypatch.setattr(fetch.subprocess, "run", run)
    assert fetch.read_token("someone") == TOKEN
    assert seen[0][seen[0].index("-a") + 1] == "someone"


def test_a_value_that_is_not_digits_is_never_sent(monkeypatch):
    result = type("R", (), {"returncode": 0, "stdout": "not-a-token\n"})()
    monkeypatch.setattr(fetch.subprocess, "run", lambda *a, **k: result)
    with pytest.raises(fetch.FlexError) as info:
        fetch.read_token("someone")
    assert "not-a-token" not in str(info.value)


def test_accepts_the_capitalised_url_element_ibkr_really_sends():
    get, _ = replies(OK.replace(b"<url>", b"<Url>").replace(b"</url>", b"</Url>"), REPORT)
    assert fetch.fetch(TOKEN, "55", "20240101", "20240301", get=get, sleep=lambda s: None) == REPORT


def test_start_date_must_be_given():
    with pytest.raises(SystemExit):
        fetch.main(["--query-id", "1"])
