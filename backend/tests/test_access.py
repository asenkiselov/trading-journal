"""API-P0-016: every route needs sign-in unless it is listed as public."""

from fastapi import APIRouter

from app.auth import PUBLIC
from app.users import create_user


def test_only_these_routes_are_public():
    assert PUBLIC == {
        ("GET", "/api/health"),
        ("POST", "/api/sessions"),
        ("GET", "/api/sessions/current"),
        ("DELETE", "/api/sessions/current"),
    }


def test_a_new_route_is_closed_until_signed_in(client, db):
    @client.app.get("/api/things")
    def things():
        return []

    assert client.get("/api/things").status_code == 401
    create_user(db, "ann", "made-up-password-1")
    client.post("/api/sessions", json={"username": "ann", "password": "made-up-password-1"})
    assert client.get("/api/things").status_code == 200


def test_every_route_not_listed_refuses_signed_out_requests(client):
    router = APIRouter(prefix="/api/things")

    @router.post("/{thing_id}")
    def change(thing_id: str):
        return []

    client.app.include_router(router)
    # the schema lists routes of included routers, which app.routes does not
    closed = [
        (method.upper(), path)
        for path, operations in client.app.openapi()["paths"].items()
        for method in operations
        if (method.upper(), path) not in PUBLIC
    ]
    assert ("POST", "/api/things/{thing_id}") in closed
    for method, path in closed:
        response = client.request(method, path.replace("{thing_id}", "1"))
        assert response.status_code == 401, path
