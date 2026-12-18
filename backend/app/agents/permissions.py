"""What an agent key may call (API-P0-005, 009, 011, 015; D8ba-7).

Reads are open except those listed in CLOSED_READS; writes are closed unless listed in AGENT_ROUTES.
So a route added later is closed to agents until someone lists it here.
"""

from fastapi import HTTPException

CLOSED_READS = {
    "/api/agent-keys",
    "/api/connections/ibkr",
    "/api/backup/status",
    "/api/import",
    "/api/import/check",
    "/api/agent-entries",
    "/api/agent-activity",  # what agents did, for the trader (10dc)
}

AGENT_ROUTES = {
    ("POST", "/api/plans"),
    ("PUT", "/api/plans/{plan_id}"),
    ("POST", "/api/plans/size"),
    ("POST", "/api/watchlist"),
    ("PATCH", "/api/watchlist/{entry_id}"),
    ("POST", "/api/sync"),
    ("POST", "/api/trades/{trade_id}/agent-entries"),
    ("POST", "/api/rules/sectors/agent-entries"),
    ("POST", "/api/analyses"),  # research and market updates (8bb)
    ("POST", "/api/bars"),  # daily price bars (10c)
}


def check(method, path):
    if method in ("GET", "HEAD"):
        allowed = path not in CLOSED_READS
    else:
        allowed = (method, path) in AGENT_ROUTES
    if not allowed:
        raise HTTPException(403, "Agents cannot do this.")
