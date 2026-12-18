"""Phase 10db Task 2: the sync history (SYNC-P1-002; D10db-3). Made-up runs only."""

from datetime import UTC, date, datetime, timedelta

from app.sync.models import ConnectionRow, SyncRun


def made_runs(db, owner, count, start=datetime(2024, 3, 1, 15, tzinfo=UTC)):
    row = ConnectionRow(
        owner_id=owner.id, broker="ibkr", query_id="55", history_start=date(2024, 3, 1)
    )
    db.add(row)
    db.flush()
    for n in range(count):
        at = start + timedelta(hours=n)
        db.add(
            SyncRun(
                owner_id=owner.id,
                connection_id=row.id,
                started_at=at,
                finished_at=at + timedelta(minutes=1),
                status="failed" if n % 2 else "ok",
                source="file" if n % 3 == 0 else "service",
                period_from=date(2024, 3, 1),
                period_to=date(2024, 3, 4),
                counts=None if n % 2 else {"newFills": n},
                skipped=["A made-up line"] if n == 4 else None,
                error="The report is not readable XML." if n % 2 else None,
            )
        )
    db.commit()


def test_history_newest_first_and_owner_only(api, other_api, db, ann):
    made_runs(db, ann, 3)
    answer = api.get("/api/sync/runs")
    assert answer.status_code == 200
    rows = answer.json()["items"]
    assert [r["startedAt"] for r in rows] == [
        "2024-03-01T17:00:00+00:00", "2024-03-01T16:00:00+00:00", "2024-03-01T15:00:00+00:00",
    ]  # fmt: skip
    assert rows[1] == {
        "id": rows[1]["id"],
        "startedAt": "2024-03-01T16:00:00+00:00",
        "finishedAt": "2024-03-01T16:01:00+00:00",
        "source": "service",
        "status": "failed",
        "periodFrom": "2024-03-01",
        "periodTo": "2024-03-04",
        "counts": None,
        "skipped": [],
        "error": "The report is not readable XML.",
    }
    assert rows[2]["source"] == "file" and rows[2]["counts"] == {"newFills": 0}
    assert answer.json()["next"] is None
    assert other_api.get("/api/sync/runs").json() == {"items": [], "next": None}


def test_fifty_a_page(api, db, ann):
    made_runs(db, ann, 53)
    first = api.get("/api/sync/runs").json()
    assert len(first["items"]) == 50 and first["next"] == 2
    second = api.get("/api/sync/runs", params={"page": 2}).json()
    assert len(second["items"]) == 3 and second["next"] is None
    assert second["items"][-1]["startedAt"] == "2024-03-01T15:00:00+00:00"
    assert {r["id"] for r in first["items"]}.isdisjoint(r["id"] for r in second["items"])
    assert api.get("/api/sync/runs", params={"page": 0}).status_code == 422
