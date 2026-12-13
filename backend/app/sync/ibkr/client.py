"""Downloads a report from the IBKR Flex Web Service, version 3. The token is read-only."""

import re
import time
import urllib.parse
import urllib.request

from defusedxml import ElementTree

from app.sync.connector import AuthError, NotAvailable, SyncError

SEND_URL = "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/SendRequest"
# "try again shortly" codes from IBKR's version 3 error table; 1018 is the rate limit
RETRY_CODES = {"1001", "1004", "1005", "1006", "1007", "1008", "1009", "1018", "1019", "1021"}
TOKEN_CODES = {"1011", "1012", "1015"}
# IBKR allows 10 requests a minute per token, so never ask faster than every 6 seconds
WAITS = [6, 10, 15, 20, 30, 45, 60, 60]


def http_get(url):
    # both addresses are checked to be https before they get here
    request = urllib.request.Request(url, headers={"User-Agent": "trading-journal"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return response.read()


def _call(url, token, params, get):
    query = urllib.parse.urlencode({"t": token, **params, "v": "3"})
    try:
        body = get(f"{url}?{query}")
    except Exception as error:
        # the error text can contain the address, and the address contains the token
        raise SyncError(f"Could not reach IBKR ({type(error).__name__}).") from None
    try:
        return body, ElementTree.fromstring(body, forbid_dtd=True)
    except Exception:
        raise SyncError("IBKR's answer was not readable.") from None


def _failure(root, token):
    code = root.findtext("ErrorCode", "?")
    message = root.findtext("ErrorMessage", "").replace(token, "[token]")[:200]
    error = AuthError if code in TOKEN_CODES else NotAvailable if code == "1003" else SyncError
    return code, error(f"IBKR refused the request: {code} {message}")


def download(token, query_id, date_from, date_to, get=http_get, sleep=time.sleep):
    # anything but digits was saved here by mistake, such as a password; never send it
    if not re.fullmatch("[0-9]+", token):
        raise AuthError("The saved value is not a Flex token (digits only).")
    params = {"q": query_id, "fd": f"{date_from:%Y%m%d}", "td": f"{date_to:%Y%m%d}"}
    for wait in [0, *WAITS]:
        if wait:
            sleep(wait)
        _, root = _call(SEND_URL, token, params, get)
        if root.findtext("Status") == "Success":
            break
        code, error = _failure(root, token)
        if code not in RETRY_CODES:
            raise error
    else:
        raise SyncError(f"IBKR was not ready after several tries (last code {code}).")

    reference = root.findtext("ReferenceCode") or ""
    address = root.findtext("Url") or root.findtext("url") or ""
    parsed = urllib.parse.urlsplit(address)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".interactivebrokers.com"):
        raise SyncError("IBKR returned an unexpected download address; nothing was sent to it.")

    for wait in WAITS:
        sleep(wait)
        body, root = _call(address, token, {"q": reference}, get)
        if root.tag != "FlexStatementResponse":
            if token.encode() in body:
                raise SyncError("The report repeats the token, so it was not kept.")
            return body
        code, error = _failure(root, token)
        if code not in RETRY_CODES:
            raise error
    raise SyncError("The report was not ready after several tries.")
