"""The passphrase is proven by typing it, as it will be on a new Mac."""

import pytest

from app.backup import command, run
from app.backup.errors import BackupError

from .conftest import PASSPHRASE


@pytest.mark.parametrize("action", [command._setup, command._test])
def test_a_typed_passphrase_that_differs_is_reported(
    engine, settings, journal, monkeypatch, action
):
    run.run_backup(engine, settings)
    monkeypatch.setattr(command.getpass, "getpass", lambda *_: "something else entirely")
    with pytest.raises(BackupError, match="passphrase"):
        action(settings)
    monkeypatch.setattr(command.getpass, "getpass", lambda *_: f"  {PASSPHRASE} ")
    action(settings)


@pytest.mark.parametrize("action", [command._list, command._test])
def test_a_missing_folder_is_said_not_taken_for_empty(settings, tmp_path, action):
    gone = settings.model_copy(update={"backup_dir": tmp_path / "gone"})
    with pytest.raises(BackupError, match="not there"):
        action(gone)


def test_an_incomplete_backup_is_not_called_the_same(
    settings, journal, engine, monkeypatch, capsys
):
    (settings.data_dir / journal["picture"]).unlink()
    assert run.run_backup(engine, settings) == "partial"
    monkeypatch.setattr(command.getpass, "getpass", lambda *_: PASSPHRASE)
    command._test(settings)
    said = capsys.readouterr().out
    assert "incomplete" in said and "same counts, totals and files" not in said
