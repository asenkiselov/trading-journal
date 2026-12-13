"""SYNC-P0-002, 003: downloading a report without ever leaking the token."""

import traceback
import urllib.error
from datetime import date

import pytest

from app.sync.connector import AuthError, NotAvailable, SyncError
from app.sync.ibkr.client import download

TOKEN = "1234567890" * 2 + "1234"  # fake, built so the public-files check ignores it
OK = (
    b"<FlexStatementResponse><Status>Success</Status><ReferenceCode>999</ReferenceCode>"
    b"<Url>https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/GetStatement</Url>"
    b"</FlexStatementResponse>"
)
REPORT = b"<FlexQueryResponse><FlexStatements/></FlexQueryResponse>"
PERIOD = (date(2024, 1, 1), date(2024, 3, 1))


def fail(code, message="x"):
    return (
        f"<FlexStatementResponse><Status>Fail</Status><ErrorCode>{code}</ErrorCode>"
        f"<ErrorMessage>{message}</ErrorMessage></FlexStatementResponse>"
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


def run(get, token=TOKEN, sleep=lambda s: None):
    return download(token, "55", *PERIOD, get=get, sleep=sleep)


def test_returns_the_report_as_received():
    get, seen = replies(OK, REPORT)
    assert run(get) == REPORT
    assert "v=3" in seen[0] and "fd=20240101" in seen[0] and "td=20240301" in seen[0]
    assert "q=999" in seen[1]


def test_waits_at_least_six_seconds_between_tries():
    get, _ = replies(OK, fail(1019), REPORT)
    waits = []
    assert run(get, sleep=waits.append) == REPORT
    assert len(waits) == 2 and min(waits) >= 6


def test_gives_up_after_bounded_tries():
    get, _ = replies(OK, *[fail(1019)] * 20)
    with pytest.raises(SyncError, match="not ready"):
        run(get)


@pytest.mark.parametrize("code", ["1012", "1015"])
def test_an_expired_or_wrong_token_is_its_own_error(code):
    get, seen = replies(fail(code, "Token has expired."))
    with pytest.raises(AuthError, match="Token has expired"):
        run(get)
    assert len(seen) == 1


@pytest.mark.parametrize("token", ["", "hunter2 password", "12 34", "1234\n"])
def test_only_digits_are_ever_sent(token):
    get, seen = replies(OK)
    with pytest.raises(AuthError):
        run(get, token=token)
    assert seen == []


@pytest.mark.parametrize(
    "address",
    [
        "http://ndcdyn.interactivebrokers.com/x",
        "https://interactivebrokers.com.example.org/x",
        "https://example.org/x",
        "",
    ],
)
def test_the_token_goes_only_to_ibkr_over_https(address):
    body = OK.replace(OK[OK.index(b"<Url>") : OK.index(b"</Url>")], b"<Url>" + address.encode())
    get, seen = replies(body)
    with pytest.raises(SyncError):
        run(get)
    assert len(seen) == 1


@pytest.mark.parametrize(
    "first",
    [
        urllib.error.URLError(f"cannot reach https://x/?t={TOKEN}"),
        fail(1014, f"query for {TOKEN} is invalid"),
        b"<html>" + TOKEN.encode(),
    ],
    ids=["network", "ibkr-message", "not-xml"],
)
def test_errors_never_contain_the_token(first):
    get, _ = replies(first)
    with pytest.raises(SyncError) as caught:
        run(get)
    shown = "".join(traceback.format_exception(caught.value))
    assert TOKEN not in shown and "http" not in str(caught.value)


def test_a_report_that_repeats_the_token_is_not_kept():
    get, _ = replies(OK, b"<FlexQueryResponse>" + TOKEN.encode() + b"</FlexQueryResponse>")
    with pytest.raises(SyncError):
        run(get)


@pytest.mark.parametrize("code", ["1001", "1018", "1019"])
def test_the_first_request_is_tried_again_too(code):
    get, seen = replies(fail(code), fail(code), OK, REPORT)
    waits = []
    assert run(get, sleep=waits.append) == REPORT
    assert len(seen) == 4 and min(waits) >= 6


@pytest.mark.parametrize("replies_before", [(), (OK,)], ids=["first-request", "download"])
def test_a_missing_statement_is_its_own_error(replies_before):
    get, _ = replies(*replies_before, fail(1003, "Statement is not available."))
    with pytest.raises(NotAvailable, match="1003"):
        run(get)
