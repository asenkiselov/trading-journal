"""The sync command: setup, run now, status and rebuilding from stored reports."""

from datetime import date

from sqlalchemy import delete

from app.journal.models import FillRecord, StopEvent, TradeRow, TrancheRow
from app.sync import command
from app.sync.models import ConnectionRow, RawReport, SyncChange


def run(live_settings, *args):
    return command.main(list(args), settings=live_settings)


def test_setup_asks_for_the_values_but_never_the_token(
    live_settings, ann, rows, monkeypatch, capsys
):
    asked = []
    answers = iter(["55", "2025-03-01", "2024-03-01"])

    def answer(question):
        asked.append(question)
        return next(answers)

    monkeypatch.setattr("builtins.input", answer)
    assert run(live_settings, "setup") == 0
    (row,) = rows(ConnectionRow)
    assert (row.query_id, row.history_start) == ("55", date(2024, 3, 1))
    assert len(asked) == 3 and not any("token" in q.lower() and "expir" not in q for q in asked)


def test_now_syncs_with_made_up_data_outside_the_real_copy(
    live_settings, ann, connection, rows, capsys
):
    assert run(live_settings, "now") == 0
    assert rows(FillRecord)
    assert "Last successful sync" in capsys.readouterr().out
    assert run(live_settings, "now") == 0 and run(live_settings, "status") == 0


def test_reprocess_rebuilds_the_same_fills(live_settings, ann, connection, rows, db):
    run(live_settings, "now")
    seen = lambda: sorted((f.execution_ref, f.price) for f in rows(FillRecord))  # noqa: E731
    before, stored = seen(), len(rows(RawReport))
    for model in (StopEvent, TrancheRow, TradeRow, SyncChange, FillRecord):
        db.execute(delete(model))
    db.commit()
    assert run(live_settings, "reprocess") == 0
    assert seen() == before and len(rows(RawReport)) == stored


def test_it_explains_what_is_missing(live_settings, ann, capsys):
    assert run(live_settings, "now") == 1
    assert "setup" in capsys.readouterr().err
