"""Phase 10dc Task 3: search research text (API-P1-002, D10dc-2)."""

import pytest

from tests.agents.conftest import agent_client, make_key
from tests.research.helpers import market, research, upload
from tests.research.test_sharing import share


@pytest.fixture
def other_agent(other_api, live_settings):
    _, key = make_key(other_api, live_settings, name="theirs")
    return agent_client(live_settings, key)


def ids(client, **params):
    response = client.get("/api/analyses", params=params)
    assert response.status_code == 200, response.text
    return [i["id"] for i in response.json()["items"]]


def test_a_word_in_the_latest_title_or_text_finds_it(agent, api):
    titled = upload(agent, research(key="t", title="Made-up breakout watch"))
    texted = upload(agent, research(symbol="BBB", markdown="A made-up Pivot near the high"))
    upload(agent, research(symbol="CCC", title="Unrelated", markdown="nothing"))
    assert ids(api, q="breakout") == [titled["id"]]
    assert ids(api, q="PIVOT") == [texted["id"]]  # case ignored
    assert ids(api, q="nowhere") == []


def test_only_the_latest_version_counts(agent, api):
    sent = upload(agent, research(key="v", markdown="first draft mentions squeeze"))
    upload(agent, research(key="v", markdown="second draft only"))
    assert ids(api, q="squeeze") == []
    assert ids(api, q="second") == [sent["id"]]


def test_every_word_must_be_there_in_any_order(agent, api):
    both = upload(agent, research(key="b", markdown="earnings gap and volume"))
    upload(agent, research(key="o", symbol="BBB", markdown="earnings only"))
    assert ids(api, q="volume earnings") == [both["id"]]
    assert ids(api, q="  earnings   volume  ") == [both["id"]]


def test_percent_and_underscore_are_taken_literally(agent, api):
    literal = upload(agent, research(key="p", markdown="up 50% on base_2"))
    upload(agent, research(key="x", symbol="BBB", markdown="up 50 on baseX2"))
    assert ids(api, q="50%") == [literal["id"]]
    assert ids(api, q="base_2") == [literal["id"]]
    assert ids(api, q="%") == [literal["id"]]
    assert ids(api, q="\\") == []


def test_search_combines_with_ticker_and_type(agent, api):
    setup = upload(agent, research(key="s", markdown="made-up flag"))
    news = upload(agent, research(key="n", type="news", markdown="made-up flag"))
    upload(agent, research(key="w", type="news", markdown="no such word"))
    upload(agent, research(key="o", symbol="BBB", markdown="made-up flag"))
    assert set(ids(api, q="flag", symbol="aaa")) == {news["id"], setup["id"]}
    assert ids(api, q="flag", type="news") == [news["id"]]


def test_others_private_research_never_matches(agent, api, other_api, other_agent):
    own = upload(agent, research(markdown="private made-up idea"))
    upload(other_agent, research(markdown="their own other text"))
    assert ids(other_api, q="private") == []
    assert ids(api, q="private") == [own["id"]]


def test_a_shared_update_is_found_only_in_the_market_list(agent, api, other_api, other_agent):
    sent = upload(agent, market(markdown="made-up breadth thrust"))
    share(api, sent["id"])
    upload(other_agent, market(markdown="their own week"))
    assert ids(other_api, q="thrust", subject="market") == [sent["id"]]
    assert ids(other_api, q="thrust") == []


def test_a_search_is_checked(api):
    refused = {"detail": [{"loc": ["query", "q"], "type": "words"}]}
    eleven = " ".join(f"w{i}" for i in range(11))
    for q in ("", "x" * 201, eleven, "   "):
        response = api.get("/api/analyses", params={"q": q})
        assert response.status_code == 422, q
        if q.strip() and len(q) <= 200:
            assert response.json() == refused


def test_one_versions_count_does_not_hide_another(agent, api, other_agent):
    """Each analysis is searched by its own latest version, whatever others have."""
    upload(agent, research(key="a", symbol="BBB", markdown="first"))
    upload(agent, research(key="a", symbol="BBB", markdown="second"))
    single = upload(agent, research(key="b", markdown="made-up wedge"))
    assert ids(api, q="wedge") == [single["id"]]
    for i in range(3):  # another owner's analysis with more versions
        upload(other_agent, research(key="c", markdown=f"their version {i}"))
    assert ids(api, q="wedge") == [single["id"]]
