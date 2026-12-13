"""Throwaway check: download one IBKR Flex report. Standard library only.

Usage: python3 fetch.py --query-id 123456 --from YYYYMMDD [--to YYYYMMDD]
The token is read from the Keychain item 'trading-journal-ibkr-flex' and never printed.
"""

import argparse
import datetime
import getpass
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

HOST = "ndcdyn.interactivebrokers.com"
SEND_URL = f"https://{HOST}/AccountManagement/FlexWebService/SendRequest"
KEYCHAIN_SERVICE = "trading-journal-ibkr-flex"
OUTPUT_DIR = Path.home() / "Library" / "Application Support" / "trading-journal" / "spike"
# "try again shortly" codes from IBKR's version 3 error table; 1018 is the rate limit
RETRY_CODES = {"1001", "1004", "1005", "1006", "1007", "1008", "1009", "1018", "1019", "1021"}
# IBKR allows 10 requests a minute per token, so never poll faster than every 6 seconds
WAITS = [6, 10, 15, 20, 30, 45, 60, 60]


class FlexError(Exception):
    pass


def http_get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Python/3.11"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def _call(url, params, token, get):
    try:
        body = get(f"{url}?{urllib.parse.urlencode(params)}")
    except Exception as exc:
        # the exception text can contain the URL, and the URL contains the token
        raise FlexError(f"request failed ({type(exc).__name__})") from None
    try:
        return body, ET.fromstring(body)
    except ET.ParseError:
        raise FlexError("response was not XML") from None


def _failure(root, token):
    code = root.findtext("ErrorCode", "?")
    message = root.findtext("ErrorMessage", "").replace(token, "[token]")
    return code, message


def fetch(token, query_id, date_from, date_to, get=http_get, sleep=time.sleep):
    params = {"t": token, "q": query_id, "fd": date_from, "td": date_to, "v": "3"}
    _, root = _call(SEND_URL, params, token, get)
    if root.findtext("Status") != "Success":
        code, message = _failure(root, token)
        raise FlexError(f"SendRequest failed: {code} {message}")

    reference = root.findtext("ReferenceCode")
    statement_url = root.findtext("Url") or root.findtext("url") or ""
    parsed = urllib.parse.urlsplit(statement_url)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".interactivebrokers.com"):
        raise FlexError("IBKR returned an unexpected download address; token not sent")

    for wait in WAITS:
        sleep(wait)
        body, root = _call(statement_url, {"t": token, "q": reference, "v": "3"}, token, get)
        if root.tag != "FlexStatementResponse":
            return body
        code, message = _failure(root, token)
        if code not in RETRY_CODES:
            raise FlexError(f"GetStatement failed: {code} {message}")
    raise FlexError("report was not ready after all retries")


def save(report, date_from, date_to, folder=OUTPUT_DIR):
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    stamp = datetime.datetime.now().strftime("%H%M%S")
    path = folder / f"flex_{date_from}_{date_to}_{stamp}.xml"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(report)
    return path


def read_token(account=None):
    result = subprocess.run(
        [
            "security",
            "find-generic-password",
            "-a",
            account or getpass.getuser(),
            "-s",
            KEYCHAIN_SERVICE,
            "-w",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise FlexError(f"no token in the Keychain item '{KEYCHAIN_SERVICE}'")
    token = result.stdout.strip()
    # a password saved here by mistake must not be sent anywhere
    if not token.isdigit():
        raise FlexError("the Keychain value is not a Flex token (digits only)")
    return token


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--query-id", required=True)
    parser.add_argument("--from", dest="date_from", required=True, help="YYYYMMDD")
    parser.add_argument("--to", dest="date_to", default=datetime.date.today().strftime("%Y%m%d"))
    parser.add_argument("--keychain-account", help="defaults to your Mac user name")
    args = parser.parse_args(argv)
    try:
        report = fetch(
            read_token(args.keychain_account), args.query_id, args.date_from, args.date_to
        )
    except FlexError as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        return 1
    print(save(report, args.date_from, args.date_to))
    return 0


if __name__ == "__main__":
    sys.exit(main())
