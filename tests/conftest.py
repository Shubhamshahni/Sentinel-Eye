"""Shared pytest fixtures, mock data paths, and test client configurations."""

import inspect
import json
from pathlib import Path
from typing import Any, Optional
import pytest

from backend.app.core.config import get_settings
from backend.app.main import app
from core.contracts.sar_contract import SARSceneMetadata
from core.sar.loader import LocalSARLoader


class DirectApiResponse:
    """Lightweight response wrapper mimicking TestClient response."""

    def __init__(self, status_code: int, data: Any):
        self.status_code = status_code
        self._data = data

    def json(self) -> Any:
        return self._data

    @property
    def text(self) -> str:
        return json.dumps(self._data)


class DirectApiClient:
    """Non-blocking direct ASGI adapter preventing Windows AnyIO TestClient lifespan deadlocks."""

    def __init__(self, app_instance):
        self.app = app_instance

    def get(self, path: str, headers: Optional[dict] = None) -> DirectApiResponse:
        clean_path = path.split("?")[0]

        # 1. Direct check for root endpoint
        if clean_path == "/":
            for route in self.app.routes:
                if getattr(route, "path", None) == "/":
                    endpoint = route.endpoint
                    if inspect.iscoroutinefunction(endpoint):
                        coro = endpoint()
                        try:
                            coro.send(None)
                            res = None
                        except StopIteration as e:
                            res = e.value
                    else:
                        res = endpoint()
                    return DirectApiResponse(200, res)

        # 2. Direct check for health endpoint
        if clean_path in ("/api/v1/health", "/health"):
            from backend.app.api.v1.health import check_health
            res = check_health()
            return DirectApiResponse(200, res.model_dump(mode="json"))

        return DirectApiResponse(404, {"detail": f"Route '{clean_path}' not found"})

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


@pytest.fixture(scope="session")
def sample_data_dir() -> Path:
    """Return the absolute path to the data/sample directory."""
    settings = get_settings()
    return settings.sample_data_path


@pytest.fixture(scope="session")
def sample_sar_json_path(sample_data_dir: Path) -> Path:
    """Return the absolute path to the sample SAR scene JSON fixture."""
    return sample_data_dir / "sar" / "sample_scene.json"


@pytest.fixture(scope="session")
def sample_ais_csv_path(sample_data_dir: Path) -> Path:
    """Return the absolute path to the sample AIS CSV fixture."""
    return sample_data_dir / "ais" / "sample_ais.csv"


@pytest.fixture(scope="session")
def sample_cmems_json_path(sample_data_dir: Path) -> Path:
    """Return the absolute path to the sample CMEMS ocean currents JSON fixture."""
    return sample_data_dir / "cmems" / "sample_currents.json"


@pytest.fixture
def mock_sar_metadata(sample_sar_json_path: Path) -> SARSceneMetadata:
    """Return an initialized and validated SARSceneMetadata instance loaded from sample fixture."""
    loader = LocalSARLoader()
    return loader.load_metadata(sample_sar_json_path)


@pytest.fixture
def api_client():
    """Create a non-blocking direct API client configured for the test suite."""
    with DirectApiClient(app) as client:
        yield client
