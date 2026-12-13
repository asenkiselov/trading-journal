from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.journal.models import FillRecord, StopEvent, TradeRow, TrancheRow
from app.main import create_app
from app.sync.apply import apply, record_report
from app.sync.ibkr.report import parse
from app.sync.models import ConnectionRow
from app.users import create_user

PASSWORD = "made-up-password-1"
ORIGIN = "http://127.0.0.1"
HISTORY = date(2024, 3, 1)


@pytest.fixture
def ann(db):
    return create_user(db, "ann", PASSWORD)


@pytest.fixture
def ingest(db, ann):
    """What a sync does with one downloaded report."""

    def ingest(raw, owner=None):
        owner = owner or ann
        report = parse(raw)
        counts = apply(db, owner.id, "ibkr", report)
        record_report(db, owner.id, "ibkr", report, "reports/made-up.xml", "0" * 64)
        db.commit()
        return counts

    return ingest


@pytest.fixture
def rows(db):
    def rows(model):
        db.expire_all()
        return list(db.scalars(select(model)))

    return rows


@pytest.fixture
def journal_rows(rows):
    return lambda: (rows(FillRecord), rows(TradeRow), rows(TrancheRow), rows(StopEvent))


@pytest.fixture
def connection(db, ann):
    row = ConnectionRow(owner_id=ann.id, broker="ibkr", query_id="55", history_start=HISTORY)
    db.add(row)
    db.commit()
    return row


class ScriptedConnector:
    """Stands in for IBKR: hands out prepared reports, or raises prepared errors."""

    broker = "ibkr"
    needs_token = False
    parse = staticmethod(parse)

    def __init__(self, *replies):
        self.replies, self.periods = list(replies), []

    def download(self, token, query_id, date_from, date_to):
        self.periods.append((date_from, date_to))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def signed_in(live_settings, name):
    client = TestClient(create_app(live_settings), base_url=ORIGIN, headers={"origin": ORIGIN})
    response = client.post("/api/sessions", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200
    return client


@pytest.fixture
def api(live_settings, ann):
    return signed_in(live_settings, "ann")


@pytest.fixture
def other_api(live_settings, db):
    create_user(db, "bob", PASSWORD)
    return signed_in(live_settings, "bob")
