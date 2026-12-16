"""Property (D8bc-3): a user only ever reads their own analyses and market updates shared now."""

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from tests.research.helpers import market, research

USERS = ("ann", "bob")
LISTS = (
    "/api/analyses",
    "/api/analyses?subject=market",
    "/api/analyses?subject=market&period=daily",
    "/api/analyses?subject=ticker",
    "/api/analyses?symbol=AAA",
    "/api/analyses?type=market",
)

step = st.one_of(
    st.tuples(
        st.just("upload"),
        st.sampled_from(USERS),
        st.sampled_from(["daily", "weekly", "ticker"]),
        st.integers(1, 3),
    ),  # fmt: skip
    st.tuples(st.sampled_from(["share", "unshare"]), st.sampled_from(USERS), st.integers(0, 20)),
)


@settings(max_examples=25, deadline=None, suppress_health_check=list(HealthCheck))
@given(steps=st.lists(step, min_size=1, max_size=8))
def test_only_own_and_currently_shared_are_read(api, other_api, steps):
    clients = {"ann": api, "bob": other_api}
    owner, kind, shared = {}, {}, set()  # by analysis id
    # what earlier examples left behind is part of the world too
    for user, client in clients.items():
        for item in client.get("/api/analyses").json()["items"]:
            owner[item["id"]], kind[item["id"]] = user, item["subject"]
            if item["shared"]:
                shared.add(item["id"])
    for action, user, *rest in steps:
        client = clients[user]
        if action == "upload":
            period, day = rest
            body = (research(title=f"t{day}") if period == "ticker"
                    else market(period=period, date=f"2024-01-0{day}"))  # fmt: skip
            sent = client.post("/api/analyses", json=body).json()
            owner[sent["id"]], kind[sent["id"]] = user, sent["subject"]
        else:
            ids = sorted(owner)
            if not ids:
                continue
            target = ids[rest[0] % len(ids)]
            response = client.post(f"/api/analyses/{target}/{action}")
            allowed = owner[target] == user and kind[target] == "market"
            if response.status_code == 200:
                assert allowed
                (shared.add if action == "share" else shared.discard)(target)
            else:
                assert response.status_code in (404, 409)
                assert response.status_code == 409 or owner[target] != user
        for viewer, reader in clients.items():
            readable = {i for i in owner if owner[i] == viewer or i in shared}
            for path in LISTS:
                seen = {item["id"] for item in reader.get(path).json()["items"]}
                assert seen <= readable, (viewer, path)
                others = {i for i in seen if owner[i] != viewer}
                if path != "/api/analyses?subject=market" and "period" not in path:
                    assert not others, (viewer, path)
            for analysis_id in owner:
                status = reader.get(f"/api/analyses/{analysis_id}").status_code
                assert status == (200 if analysis_id in readable else 404), (viewer, analysis_id)
