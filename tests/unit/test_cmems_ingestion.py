"""Unit tests for Copernicus Marine (CMEMS) ocean current ingestion module (Track C)."""

import json
from datetime import datetime, timezone
from pathlib import Path
import pytest

from core.contracts.cmems_contract import OceanCurrentGrid
from core.contracts.types import BoundingBox, TimestampRange
from core.errors import ClientNotConfiguredError, ClientUnimplementedError, DataIngestionError, ValidationError
from core.cmems.client import CopernicusMarineClient
from core.cmems.reader import LocalCMEMSReader
from core.cmems.validator import CMEMSValidator


# ============================================================================
# CMEMS Validator Tests
# ============================================================================


def test_cmems_validator_variables():
    """Verify detection of eastward and northward current velocity variables."""
    assert CMEMSValidator.validate_variables(["uo", "vo"])
    assert CMEMSValidator.validate_variables(["eastward_sea_water_velocity", "northward_sea_water_velocity"])
    assert CMEMSValidator.validate_variables(["u_velocity", "v_velocity", "temperature"])

    # Missing northward component
    assert not CMEMSValidator.validate_variables(["uo", "salinity"])
    with pytest.raises(ValidationError):
        CMEMSValidator.validate_variables(["uo", "salinity"], raise_error=True)


def test_cmems_validator_dimensions():
    """Verify coordinate dimension validation."""
    assert CMEMSValidator.validate_dimensions(["latitude", "longitude", "time", "depth"])
    assert CMEMSValidator.validate_dimensions(["lat", "lon"])
    assert not CMEMSValidator.validate_dimensions(["time", "depth"])

    with pytest.raises(ValidationError):
        CMEMSValidator.validate_dimensions(["time"], raise_error=True)


def test_cmems_validator_units():
    """Verify current velocity unit format validation."""
    assert CMEMSValidator.validate_units("m/s", "m/s")
    assert CMEMSValidator.validate_units("m s-1", "m s-1")
    assert CMEMSValidator.validate_units("meters/second", "meters/second")

    assert not CMEMSValidator.validate_units("knots", "knots")
    with pytest.raises(ValidationError):
        CMEMSValidator.validate_units("km/h", "m/s", raise_error=True)


def test_cmems_validator_physical_realism():
    """Verify rejection of unphysically high current velocities (> 10 m/s)."""
    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=1.1, max_lon=103.1)
    unphysical_grid = OceanCurrentGrid(
        dataset_id="test_excessive_current",
        timestamp=datetime.now(timezone.utc),
        bbox=bbox,
        latitudes=[1.0, 1.1],
        longitudes=[103.0, 103.1],
        u_velocity=[[0.2, 0.3], [0.1, 45.0]],  # 45 m/s is unphysical!
        v_velocity=[[0.1, 0.1], [0.1, 0.1]],
    )
    assert not CMEMSValidator.validate_grid(unphysical_grid)
    with pytest.raises(ValidationError):
        CMEMSValidator.validate_grid(unphysical_grid, raise_error=True)


# ============================================================================
# Local CMEMS Reader Tests & Sample Fixture Verification
# ============================================================================


def test_local_cmems_reader_sample_json_fixture(sample_cmems_json_path: Path):
    """Verify reading real sample fixture data/sample/cmems/sample_currents.json."""
    assert sample_cmems_json_path.exists()
    reader = LocalCMEMSReader()
    grid = reader.read_dataset(sample_cmems_json_path)

    assert grid.dataset_id == "SYNTHETIC_GLOBAL_ANALYSISFORECAST_PHY_001_024"
    assert len(grid.latitudes) == 4
    assert len(grid.longitudes) == 5
    assert len(grid.u_velocity) == 4
    assert len(grid.v_velocity) == 4
    for row in grid.u_velocity:
        assert len(row) == 5
    for row in grid.v_velocity:
        assert len(row) == 5

    # Check realistic speed bounds
    assert CMEMSValidator.validate_grid(grid)
    for row in grid.u_velocity:
        for u in row:
            assert 0.0 <= u <= 2.0
    for row in grid.v_velocity:
        for v in row:
            assert -2.0 <= v <= 0.0


def test_local_cmems_reader_synthetic_grid():
    """Verify synthetic ocean current grid generation has correct bounds and realistic speeds."""
    reader = LocalCMEMSReader()
    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=2.0, max_lon=104.0)

    grid = reader.generate_synthetic_grid(bbox, resolution_deg=0.2, mean_u=0.3, mean_v=-0.2)

    assert grid.bbox.min_lat == 1.0
    assert grid.bbox.max_lat == 2.0
    assert len(grid.latitudes) > 0
    assert len(grid.longitudes) > 0
    assert len(grid.u_velocity) == len(grid.latitudes)
    assert len(grid.v_velocity) == len(grid.latitudes)

    # Physical validity of synthetic grid
    assert CMEMSValidator.validate_grid(grid)


def test_local_cmems_reader_json_file(tmp_path: Path):
    """Verify reading a structured JSON CMEMS mock file and spatial subsetting."""
    reader = LocalCMEMSReader(base_directory=tmp_path)
    json_path = tmp_path / "mock_cmems.json"

    data = {
        "dataset_id": "cmems_mock_json",
        "timestamp": "2026-11-03T00:00:00+00:00",
        "bbox": {"min_lat": 1.0, "min_lon": 103.0, "max_lat": 1.4, "max_lon": 103.4},
        "depth": 0.0,
        "latitudes": [1.0, 1.2, 1.4],
        "longitudes": [103.0, 103.2, 103.4],
        "u_velocity": [
            [0.10, 0.12, 0.14],
            [0.15, 0.17, 0.19],
            [0.20, 0.22, 0.24],
        ],
        "v_velocity": [
            [-0.05, -0.06, -0.07],
            [-0.08, -0.09, -0.10],
            [-0.11, -0.12, -0.13],
        ],
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f)

    # 1. Full grid read
    grid = reader.read_dataset(json_path)
    assert grid.dataset_id == "cmems_mock_json"
    assert len(grid.latitudes) == 3

    # 2. Subsetting with smaller bounding box
    sub_bbox = BoundingBox(min_lat=1.1, min_lon=103.1, max_lat=1.5, max_lon=103.5)
    subset_grid = reader.read_dataset(json_path, bbox=sub_bbox)
    assert len(subset_grid.latitudes) == 2
    assert len(subset_grid.longitudes) == 2


def test_local_cmems_reader_missing_file():
    """Verify reader raises DataIngestionError on nonexistent file."""
    reader = LocalCMEMSReader()
    with pytest.raises(DataIngestionError):
        reader.read_dataset("nonexistent_cmems_file.nc")


# ============================================================================
# Copernicus Marine Client Tests
# ============================================================================


def test_copernicus_marine_client_unconfigured():
    """Verify CMEMS client behavior when credentials are missing."""
    client = CopernicusMarineClient(username=None, password=None)
    assert not client.is_configured

    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=2.0, max_lon=104.0)
    tr = TimestampRange(
        start_time=datetime(2026, 11, 1, tzinfo=timezone.utc),
        end_time=datetime(2026, 11, 2, tzinfo=timezone.utc),
    )
    assert client.search_datasets(bbox, tr) == []

    with pytest.raises(ClientNotConfiguredError):
        client.search_datasets(bbox, tr, raise_if_unconfigured=True)

    with pytest.raises(ClientNotConfiguredError):
        client.download_current_subset("DATASET_001", bbox, tr, "data/raw")


def test_copernicus_marine_client_configured_stub():
    """Verify CMEMS client raises explicit ClientUnimplementedError for stubbed remote operations."""
    client = CopernicusMarineClient(username="test_user", password="test_password")
    assert client.is_configured

    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=2.0, max_lon=104.0)
    tr = TimestampRange(
        start_time=datetime(2026, 11, 1, tzinfo=timezone.utc),
        end_time=datetime(2026, 11, 2, tzinfo=timezone.utc),
    )

    with pytest.raises(ClientUnimplementedError) as exc_info:
        client.search_datasets(bbox, tr)
    assert "external API stub" in str(exc_info.value)

    with pytest.raises(ClientUnimplementedError) as exc_info:
        client.download_current_subset("GLOBAL_ANALYSISFORECAST_PHY_001_024", bbox, tr, "data/raw")
    assert "external API stub" in str(exc_info.value)
