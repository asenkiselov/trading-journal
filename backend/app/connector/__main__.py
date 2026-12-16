"""python -m app.connector --key-item trading-journal-... [--url ...] [--files-dir ...]"""

import argparse
import sys

import anyio

from app.connector.client import Api, Refused, check_url, read_key
from app.connector.server import build


def arguments(argv):
    parser = argparse.ArgumentParser(
        prog="python -m app.connector",
        description="MCP connector for the trading journal (stdio).",
        allow_abbrev=False,
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--key-item", help="Keychain item the app showed for the agent key")
    source.add_argument("--key-command", help=argparse.SUPPRESS)  # tests only
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--files-dir", default=None, help="the one folder files may be read from")
    return parser.parse_args(argv)


def main(argv=None):
    sent = arguments(sys.argv[1:] if argv is None else argv)
    try:
        url = check_url(sent.url)
        key = read_key(item=sent.key_item, command=sent.key_command)
        api = Api(url, key)
        anyio.run(api.check)
        server = build(api, files_dir=sent.files_dir)
    except Refused as refused:
        # stdout carries only the protocol
        print(f"trading journal connector: {refused}", file=sys.stderr)
        sys.exit(1)
    except Exception as error:  # noqa: BLE001 - one line; a traceback could hold the key
        # the type alone says where to look and cannot carry the key
        print(
            f"trading journal connector: could not start ({type(error).__name__}).", file=sys.stderr
        )
        sys.exit(1)
    server.run("stdio")


if __name__ == "__main__":
    main()
