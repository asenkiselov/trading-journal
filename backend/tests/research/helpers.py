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
