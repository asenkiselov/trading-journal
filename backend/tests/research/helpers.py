import base64

PNG = b"\x89PNG\r\n\x1a\n" + b"made-up picture"
JPEG = b"\xff\xd8\xff" + b"made-up picture"
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"made-up"
PDF = b"%PDF-1.7\n" + b"made-up document"


def encoded(content, name="chart.png"):
    return {"name": name, "data": base64.b64encode(content).decode()}


def research(**more):
    return {
        "symbol": "AAA",
        "type": "setup",
        "date": "2024-01-02",
        "verdict": "CONDITIONAL_PASS",
        "title": "Made-up setup",
        "markdown": "# Made-up\n\nNothing real here.",
    } | more


def market(**more):
    return {
        "subject": "market",
        "period": "weekly",
        "date": "2024-01-05",
        "title": "Made-up week",
        "markdown": "## What happened\n\nMade-up text.",
    } | more


def upload(client, body, status=201):
    response = client.post("/api/analyses", json=body)
    assert response.status_code == status, response.text
    return response.json()


BLOCKS = {
    "gate": {"status": "RED", "weeks": 3, "toYellow": "made-up", "toGreen": "made-up"},
    "indexes": [
        {"symbol": "AAA", "close": "99", "average50": "100", "slope": "falling"},
        {"symbol": "BBB", "close": "110", "average50": "100", "slope": "rising"},
    ],
    "state": {"distribution": "SEVERE", "distributionDays": 6, "rallyDay": 1, "exposure": "0-25%"},
    "days": [
        {"date": "2024-01-08", "note": "made-up", "moves": [{"symbol": "AAA", "change": "-1.3"}]}
    ],
    "sectors": [{"name": "Made-up", "change": "6.2", "mark": "long"}],
    "events": [{"date": "2024-01-16", "what": "Made-up event", "importance": "high"}],
}
