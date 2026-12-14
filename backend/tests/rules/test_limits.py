"""RUL-P0-015: dated limit sets with two tiers. All figures are made up."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.rules.limits import LimitHistory, Saved, Tier
from app.rules.models import LimitSet
from tests.rules.conftest import BLANK

NOON = datetime(2024, 3, 4, 17, 0, tzinfo=UTC)


def saved(at, risk):
    return Saved(at, Tier.model_validate(BLANK | {"riskPerTrade": risk}))


def test_the_last_set_saved_before_an_instant_is_in_force():
    history = LimitHistory([saved(NOON, "1"), saved(NOON + timedelta(hours=1), "2")])
    at = lambda **after: history.in_force(NOON + timedelta(**after))  # noqa: E731
    assert (at(minutes=1)[0].risk_per_trade, at(minutes=1)[1]) == (1, False)
    # saved at that very instant is not before it
    assert (at(hours=1)[0].risk_per_trade, at(hours=1)[1]) == (1, False)
    assert (at(hours=2)[0].risk_per_trade, at(hours=2)[1]) == (2, False)


def test_before_the_first_save_the_current_set_counts_and_is_marked():
    history = LimitHistory([saved(NOON, "1"), saved(NOON + timedelta(hours=1), "2")])
    tier, retrospective = history.in_force(NOON - timedelta(days=1))
    assert (tier.risk_per_trade, retrospective) == (2, True)


def test_with_nothing_saved_every_limit_is_blank():
    tier, retrospective = LimitHistory([]).in_force(NOON)
    assert set(tier.model_dump().values()) == {None}
    assert retrospective


def test_a_clock_that_stepped_back_does_not_revive_an_older_set():
    history = LimitHistory([saved(NOON, "1"), saved(NOON - timedelta(minutes=5), "2")])
    assert history.in_force(NOON + timedelta(hours=1))[0].risk_per_trade == 2


def test_the_app_ships_with_no_limits(api):
    assert api.get("/api/rules").json()["limits"] is None


def test_each_save_adds_a_row_and_earlier_rows_never_change(api, save, db):
    before = datetime.now(UTC)
    first = save(drawdown={"riskPerTrade": "0.75", "openPositions": "4"})["limits"]
    stored = lambda: [  # noqa: E731
        (r.id, r.saved_at, r.active, r.drawdown, r.normal)
        for r in db.scalars(select(LimitSet).order_by(LimitSet.seq)).all()
    ]
    one = stored()
    db.expire_all()
    second = save("normal", drawdown={"riskPerTrade": "0.9"}, normal={"riskPerTrade": "1.5"})
    two = stored()
    assert (len(one), len(two), two[0]) == (1, 2, one[0])
    assert before <= one[0][1] <= two[1][1] <= datetime.now(UTC)
    assert first["drawdown"] == BLANK | {"riskPerTrade": "0.75", "openPositions": "4"}
    assert (second["limits"]["active"], second["limits"]["normal"]["riskPerTrade"]) == (
        "normal",
        "1.5",
    )
    assert api.get("/api/rules").json() == second


@pytest.mark.parametrize(
    "field, value",
    [
        ("riskPerTrade", "-0.1"),
        ("riskPerTrade", "100.01"),
        ("riskPerTrade", 1),
        ("riskPerTrade", 0.3),
        ("riskPerTrade", "NaN"),
        ("riskPerTrade", "abc"),
        ("riskPerTrade", "-0"),
        ("riskPerTrade", "1_0"),
        ("riskPerTrade", "1e1"),
        ("lossPerDay", "-1"),
        ("openPositions", "3.5"),
        ("openPositions", "-1"),
        ("openPositions", 3),
        ("newTradesPerDay", True),
    ],
)
def test_unusable_limits_are_refused(api, save, field, value):
    save(drawdown={field: value}, status=422)
    assert api.get("/api/rules").json()["limits"] is None


def test_the_edges_are_accepted(save):
    tier = save(drawdown={"riskPerTrade": "100", "stopDistance": "0", "openPositions": "0"})
    assert tier["limits"]["drawdown"]["riskPerTrade"] == "100"


def test_a_forgotten_limit_is_refused_rather_than_blanked(api):
    short = {k: v for k, v in BLANK.items() if k != "stopDistance"}
    body = {"basedOn": None, "active": "normal", "drawdown": short, "normal": BLANK}
    assert api.post("/api/rules/limits", json=body).status_code == 422


def test_the_time_cannot_be_chosen(api):
    body = {"basedOn": None, "active": "normal", "drawdown": BLANK, "normal": BLANK}
    late = body | {"savedAt": "2020-01-01T00:00:00Z"}
    assert api.post("/api/rules/limits", json=late).status_code == 422


def test_a_screen_left_open_cannot_undo_a_later_change(api, save):
    save(drawdown={"riskPerTrade": "1"})
    stale = {"basedOn": None, "active": "normal", "drawdown": BLANK, "normal": BLANK}
    assert api.post("/api/rules/limits", json=stale).status_code == 409
    assert api.get("/api/rules").json()["limits"]["active"] == "drawdown"


def test_limits_belong_to_one_owner(save, other_api, client):
    save(drawdown={"riskPerTrade": "1"})
    assert other_api.get("/api/rules").json()["limits"] is None
    assert client.get("/api/rules").status_code == 401
    assert client.post("/api/rules/limits", json={}).status_code == 401
