"""Integration tests for FastAPI application startup, root, and health endpoints."""

from datetime import datetime
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings


def test_root_endpoint(api_client: TestClient):
    """Verify application startup and root endpoint service details."""
    settings = get_settings()
    response = api_client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == settings.APP_NAME
    assert data["version"] == settings.APP_VERSION
    assert data["docs"] == "/docs"
    assert data["health"] == f"{settings.API_V1_PREFIX}/health"


def test_health_check_endpoint(api_client: TestClient):
    """Verify health check endpoint returns 200, valid schema, and component readiness."""
    settings = get_settings()
    response = api_client.get(f"{settings.API_V1_PREFIX}/health")
    assert response.status_code == 200
    data = response.json()

    # Validate overall status
    assert data["status"] == "healthy"
    assert data["version"] == settings.APP_VERSION
    assert data["environment"] == settings.APP_ENV
    assert "timestamp" in data

    # Verify timestamp format is valid ISO8601
    parsed_ts = datetime.fromisoformat(data["timestamp"])
    assert parsed_ts is not None

    # Verify component readiness reporting for ingestion foundations
    # Note: sar, ais, and cmems engines are ingestion scaffolding foundations in Phase 1,
    # not full operational processing engines (which are developed in Phases 2-5).
    assert "modules" in data
    modules = data["modules"]
    assert modules["sar_engine"] == "ready"
    assert modules["ais_engine"] == "ready"
    assert modules["cmems_engine"] == "ready"
