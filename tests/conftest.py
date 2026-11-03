"""Shared pytest fixtures, mock data paths, and test client configurations."""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.main import app
from core.contracts.sar_contract import SARSceneMetadata
from core.sar.loader import LocalSARLoader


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
    """Create a FastAPI TestClient configured for the test suite."""
    with TestClient(app) as client:
        yield client
