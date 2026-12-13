"""The IBKR connector: the only part of the app that knows IBKR names."""

from app.sync.ibkr.client import download
from app.sync.ibkr.report import parse


class IbkrConnector:
    broker = "ibkr"
    needs_token = True
    download = staticmethod(download)
    parse = staticmethod(parse)
