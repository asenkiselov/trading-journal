"""SYNC-P0-003: one component reads secrets, from the Keychain or from files."""

import pytest

from app import secrets as store


def test_reads_from_files(tmp_path):
    (tmp_path / "ibkr-flex").write_text("111\n")
    assert store.FileStore(tmp_path).get("ibkr-flex") == "111"


@pytest.mark.parametrize("name", ["../x", "a/b", ""])
def test_file_names_cannot_escape_the_folder(tmp_path, name):
    with pytest.raises(store.SecretError):
        store.FileStore(tmp_path).get(name)


def test_keychain_uses_the_configured_account(monkeypatch):
    seen = []

    def run(command, **kwargs):
        seen.append(command)
        return type("R", (), {"returncode": 0, "stdout": "222\n"})()

    monkeypatch.setattr(store.subprocess, "run", run)
    assert store.KeychainStore("someone").get("ibkr-flex") == "222"
    assert seen[0][1:6] == [
        "find-generic-password",
        "-a",
        "someone",
        "-s",
        "trading-journal-ibkr-flex",
    ]


def test_missing_secret_is_named_and_no_output_is_echoed(monkeypatch):
    result = type("R", (), {"returncode": 44, "stdout": "leak", "stderr": "leak"})()
    monkeypatch.setattr(store.subprocess, "run", lambda *a, **k: result)
    with pytest.raises(store.SecretError) as info:
        store.KeychainStore("someone").get("ibkr-flex")
    assert "ibkr-flex" in str(info.value) and "leak" not in str(info.value)


def test_no_source_configured_gives_no_secrets(settings):
    with pytest.raises(store.SecretError):
        store.from_settings(settings).get("ibkr-flex")


def test_source_follows_settings(settings, tmp_path):
    settings.keychain_account = "someone"
    assert isinstance(store.from_settings(settings), store.KeychainStore)
    settings.keychain_account, settings.secrets_dir = None, tmp_path
    assert isinstance(store.from_settings(settings), store.FileStore)
