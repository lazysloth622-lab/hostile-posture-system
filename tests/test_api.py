"""Unit tests for FastAPI endpoints and event generation.
"""

import pytest
from fastapi.testclient import TestClient
from api.server import app

client = TestClient(app)

def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "demo_mode" in data
    assert "temporal_mode" in data

def test_privacy_endpoint():
    response = client.post("/privacy", json={"enabled": True})
    assert response.status_code == 200
    assert response.json()["privacy"] is True

    response = client.post("/privacy", json={"enabled": False})
    assert response.status_code == 200
    assert response.json()["privacy"] is False
