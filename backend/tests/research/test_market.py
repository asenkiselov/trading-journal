"""Market updates as text (8bb): own key, period, newest date first; sharing comes in 8bc."""

import base64

import pytest

from app.research.models import Analysis
from tests.agents.helpers import a_trade
from tests.plans.helpers import PLAN
from tests.research.helpers import PNG, market, research, upload


def test_market_lists_are_newest_date_first_whatever_the_upload_order(agent, api):
    this_week = upload(agent, market(date="2024-01-12"))
    last_week = upload(agent, market(date="2024-01-05"))  # sent later
    found = api.get("/api/analyses?subject=market&period=weekly").json()["items"]
    assert [i["id"] for i in found] == [this_week["id"], last_week["id"]]
    assert all(i["sharedBy"] is None and i["shared"] is False for i in found)


def test_a_market_update_has_no_plan_or_trade(agent, api):
    plan = api.post("/api/plans", json=PLAN).json()["id"]
    response = agent.post("/api/analyses", json=market(planId=plan))
    assert response.status_code == 422
    assert response.json()["detail"] == [{"loc": ["body", "planId"], "type": "not_for_market"}]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        (market(symbol="AAA"), "symbol"),
        (market(period=None), "period"),
        (market(type="news"), "type"),
        (research(type=None), "type"),
        (research(period="daily"), "period"),
        (research(key="market:daily:2024-01-02"), "key"),
    ],
)
def test_a_wrong_shape_names_its_field(agent, body, field):
    response = agent.post("/api/analyses", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize("field", ["title", "markdown", "verdict"])
def test_an_unusable_character_is_refused_by_name(agent, db, field):
    response = agent.post("/api/analyses", json=research(**{field: "a\u0000b"}))
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
    assert db.query(Analysis).count() == 0


@pytest.mark.parametrize("day", ["1900-01-01", "2200-01-01"])
def test_a_date_out_of_range_is_refused(agent, day):
    assert agent.post("/api/analyses", json=market(date=day)).status_code == 422


def test_wrapped_and_data_address_base64_are_read(agent):
    data = base64.b64encode(PNG).decode()
    wrapped = "\n".join(data[i : i + 8] for i in range(0, len(data), 8))
    files = [
        {"name": "a.png", "data": wrapped},
        {"name": "b.png", "data": "data:image/png;base64," + data},
    ]
    sent = upload(agent, research(files=files))
    assert [f["contentType"] for f in sent["latest"]["files"]] == ["image/png", "image/png"]


def test_a_link_must_be_on_the_same_ticker(agent, api):
    plan = api.post("/api/plans", json=PLAN).json()["id"]  # a plan on AAA
    trade = a_trade(api, symbol="BBB")
    response = agent.post("/api/analyses", json=research(symbol="CCC", planId=plan))
    assert response.json()["detail"][0] == {"loc": ["body", "planId"], "type": "other_ticker"}
    response = agent.post("/api/analyses", json=research(tradeId=trade))
    assert response.json()["detail"][0] == {"loc": ["body", "tradeId"], "type": "other_ticker"}


def test_a_resend_without_its_link_is_a_repeat(agent, api):
    plan = api.post("/api/plans", json=PLAN).json()["id"]
    upload(agent, research(key="k", planId=plan))
    again = upload(agent, research(key="k"), status=200)
    assert again["repeated"] is True and again["planId"] == plan
