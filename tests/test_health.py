"""Unit tests for FastAPI health check and root endpoints."""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


@pytest.fixture
def client():
    """Create a FastAPI TestClient."""
    return TestClient(app)


def test_root_endpoint(client: TestClient):
    """Verify root endpoint provides API details."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "P-Senti"
    assert data["version"] == "1.0.0"
    assert data["docs"] == "/docs"
    assert data["health"] == "/api/v1/health"


def test_health_check_endpoint(client: TestClient):
    """Verify health check endpoint returns 200 and required fields."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["version"] == "1.0.0"
    assert "timestamp" in data
    assert "environment" in data
    assert "modules" in data
    assert data["modules"]["sar_engine"] == "ready"
    assert data["modules"]["ais_engine"] == "ready"
    assert data["modules"]["cmems_engine"] == "ready"
