"""Endpoint tests for /api/analyze (video upload) and /api/events."""

import os
import pytest
from fastapi.testclient import TestClient
from api.server import app

client = TestClient(app)

BRAWL = os.path.join(os.path.dirname(__file__), "..", "demo_assets", "test_brawl.mp4")


@pytest.mark.skipif(not os.path.exists(BRAWL), reason="demo asset missing")
def test_analyze_brawl_mock_mode():
    with open(BRAWL, "rb") as f:
        response = client.post(
            "/api/analyze",
            files={"file": ("test_brawl.mp4", f, "video/mp4")},
            data={"max_frames": "12", "privacy": "false"},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["frames_processed"] <= 12
    assert data["mode"] in ("mock", "live")
    assert isinstance(data["events"], list)
    assert isinstance(data["per_class_counts"], dict)
    assert "max_score" in data and "analyze_seconds" in data
    if data["mode"] != "live":
        assert data["mock_simulated"] is True


def test_analyze_rejects_bad_extension():
    response = client.post(
        "/api/analyze",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert response.status_code == 400


def test_events_endpoint_shape():
    response = client.get("/api/events")
    assert response.status_code == 200
    data = response.json()
    assert "count" in data and "events" in data
    assert isinstance(data["events"], list)
