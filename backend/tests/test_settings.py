import pytest

from app.db import database_url
from app.settings import Settings, SettingsError

NAMES = ["ENV_NAME", "DB_NAME", "DB_PASSWORD", "DB_PASSWORD_FILE", "DATA_DIR", "DB_PORT"]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)


def test_missing_settings_are_named():
    with pytest.raises(SettingsError) as info:
        Settings.load()
    for name in ("ENV_NAME", "DB_NAME", "DATA_DIR"):
        assert name in str(info.value)


def test_values_are_not_echoed(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "hunter2-secret")
    monkeypatch.setenv("DB_PORT", "not-a-port-hunter3")
    with pytest.raises(SettingsError) as info:
        Settings.load()
    assert "hunter" not in str(info.value) and "DB_PORT" in str(info.value)


def test_password_can_come_from_a_file(tmp_path, monkeypatch):
    secret = tmp_path / "db_password"
    secret.write_text("from-file\n")
    monkeypatch.setenv("DB_PASSWORD_FILE", str(secret))
    settings = Settings.load(env_name="test", db_name="journal_test", data_dir=tmp_path)
    assert database_url(settings).password == "from-file"


def test_password_is_required(tmp_path):
    with pytest.raises(SettingsError, match="DB_PASSWORD"):
        Settings.load(env_name="test", db_name="journal_test", data_dir=tmp_path)


def test_password_is_hidden_when_printed(settings):
    assert "pw" not in repr(settings.db_password)
    assert ":pw@" not in str(database_url(settings))


@pytest.mark.parametrize("env_name", ["test", "dev"])
def test_only_the_real_copy_may_use_the_real_database(tmp_path, env_name):
    with pytest.raises(SettingsError, match="journal_real"):
        Settings.load(env_name=env_name, db_name="journal_real", db_password="x", data_dir=tmp_path)
