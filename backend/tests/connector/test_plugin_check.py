"""Phase 10b: the plugin check reads the same tool list the connector serves."""

import importlib.util
from pathlib import Path

from app.connector.client import Api
from app.connector.server import build
from tests.connector.conftest import tools
from tests.journal.conftest import ORIGIN

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check_plugins.py"


def test_plugin_check_reads_every_served_tool():
    spec = importlib.util.spec_from_file_location("check_plugins", SCRIPT)
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    served = {t.name for t in tools(build(Api(ORIGIN, "made-up-key")))}
    assert check.known_tools() == served
