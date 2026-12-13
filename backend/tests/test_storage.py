"""SYNC-P0-007: files are kept as received, readable only by the user, never overwritten."""

import hashlib
import stat

import pytest

from app.storage import LocalStorage


def test_saves_privately_and_reads_back(tmp_path):
    storage = LocalStorage(tmp_path)
    name, digest = storage.save("reports", b"<x/>", ".xml")
    assert storage.read(name) == b"<x/>" and digest == hashlib.sha256(b"<x/>").hexdigest()
    assert name.startswith("reports/") and name.endswith(".xml")
    assert stat.S_IMODE((tmp_path / name).stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "reports").stat().st_mode) == 0o700


def test_never_overwrites(tmp_path):
    storage = LocalStorage(tmp_path)
    first, _ = storage.save("reports", b"same", ".xml")
    second, _ = storage.save("reports", b"same", ".xml")
    assert first != second


@pytest.mark.parametrize("name", ["../outside", "/etc/hosts", "reports/../../x"])
def test_reads_stay_inside_the_folder(tmp_path, name):
    with pytest.raises(ValueError):
        LocalStorage(tmp_path / "data").read(name)
