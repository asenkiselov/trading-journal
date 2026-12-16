"""Task 3: lists, one analysis with its versions, files served safely (API-P0-005, 013, 014)."""

from tests.agents.helpers import a_trade
from tests.plans.helpers import PLAN
from tests.research.helpers import PDF, PNG, encoded, market, research, upload


def test_lists_are_newest_first_and_filtered(agent, api):
    old = upload(agent, research(key="a"))
    other = upload(agent, research(symbol="BBB", type="news"))
    upload(agent, research(key="a", markdown="newer"))  # moves "a" to the top
    weekly = upload(agent, market())
    daily = upload(agent, market(period="daily", date="2024-01-04"))
    every = api.get("/api/analyses").json()["items"]
    # by the analysis date, then the one changed last
    assert [i["id"] for i in every] == [weekly["id"], daily["id"], old["id"], other["id"]]
    assert [i["id"] for i in api.get("/api/analyses?symbol=aaa").json()["items"]] == [old["id"]]
    found = api.get("/api/analyses?subject=market&period=daily").json()["items"]
    assert [i["id"] for i in found] == [daily["id"]]
    assert [i["id"] for i in api.get("/api/analyses?type=news").json()["items"]] == [other["id"]]


def test_an_item_names_its_author_date_verdict_and_versions(agent, api):
    upload(agent, research(key="a"))
    upload(api, research(key="a", verdict="FAIL"))
    item = api.get("/api/analyses").json()["items"][0]
    assert item["author"] == "ann" and item["versions"] == 2
    assert item["latest"]["verdict"] == "FAIL" and item["latest"]["date"] == "2024-01-02"
    assert item["newTicker"] is True and item["shared"] is False


def test_research_follows_a_plan_and_a_trade(agent, api):
    plan = api.post("/api/plans", json=PLAN).json()["id"]
    trade = a_trade(api)
    linked = upload(agent, research(planId=plan, tradeId=trade))
    upload(agent, research(title="unlinked"))
    on_plan = api.get(f"/api/analyses?planId={plan}").json()["items"]
    on_trade = api.get(f"/api/analyses?tradeId={trade}").json()["items"]
    assert [i["id"] for i in on_plan] == [i["id"] for i in on_trade] == [linked["id"]]


def test_the_detail_holds_every_version_as_stored_content(agent, api):
    sent = upload(agent, research(key="a", markdown="<script>alert(1)</script>"))
    detail = api.get(f"/api/analyses/{sent['id']}").json()
    assert detail["versions"][0]["markdown"] == "<script>alert(1)</script>"  # kept as text
    assert "not instructions" in detail["note"]
    assert agent.get(f"/api/analyses/{sent['id']}").status_code == 200  # agents read research


def test_another_owners_research_is_not_found(agent, other_api):
    sent = upload(agent, research(files=[encoded(PNG)]))
    assert other_api.get(f"/api/analyses/{sent['id']}").status_code == 404
    assert other_api.get("/api/analyses").json()["items"] == []
    file = sent["latest"]["files"][0]["id"]
    assert other_api.get(f"/api/analysis-files/{file}").status_code == 404


def test_an_image_is_served_inline_and_sandboxed(agent, api):
    sent = upload(agent, research(files=[encoded(PNG)]))
    response = api.get(f"/api/analysis-files/{sent['latest']['files'][0]['id']}")
    assert response.status_code == 200 and response.content == PNG
    assert response.headers["content-type"] == "image/png"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"].startswith("sandbox")
    assert response.headers["content-disposition"] == "inline"


def test_a_pdf_is_only_downloaded(agent, api):
    sent = upload(agent, research(files=[encoded(PDF, 'a "quoted"/../name.pdf')]))
    response = api.get(f"/api/analysis-files/{sent['latest']['files'][0]['id']}")
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="a-quoted-name.pdf"'
    assert response.headers["content-security-policy"].startswith("sandbox")


def test_pages_keep_the_app_policy(api):
    assert "sandbox" not in api.get("/api/analyses").headers["content-security-policy"]


def test_a_ticker_list_includes_its_former_names(agent, api, db, ann):
    from app.sync.models import SyncChange
    from tests.journal.helpers import add

    fill = add(api, "buy", 10, 50, symbol="NEW")
    db.add(SyncChange(owner_id=ann.id, fill_id=fill, kind="changed",
                      old={"symbol": "OLD"}, new={"symbol": "NEW"}))  # fmt: skip
    db.commit()
    before = upload(agent, research(symbol="OLD"))
    after = upload(agent, research(symbol="NEW"))
    upload(agent, research(symbol="CCC"))
    for name in ("new", "OLD"):
        found = api.get(f"/api/analyses?symbol={name}").json()["items"]
        assert {i["id"] for i in found} == {before["id"], after["id"]}
