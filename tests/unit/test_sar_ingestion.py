"""Unit tests for Sentinel-1 SAR ingestion module (Track A)."""

import json
from datetime import datetime, timezone
from pathlib import Path
import pytest
import numpy as np

from core.contracts.sar_contract import PolarizationEnum, SARProductType, SARSceneMetadata
from core.contracts.types import BoundingBox, TimestampRange
from core.errors import ClientNotConfiguredError, ClientUnimplementedError, DataIngestionError, ValidationError
from core.sar.client import CopernicusDataSpaceClient
from core.sar.loader import LocalSARLoader
from core.sar.validator import SARValidator


# ============================================================================
# SAR Validator Tests
# ============================================================================


def test_sar_validator_scene_structure_directory(tmp_path: Path):
    """Verify SARValidator detects valid Sentinel-1 directory structures."""
    # Empty dir without manifest should fail
    empty_dir = tmp_path / "empty_sar"
    empty_dir.mkdir()
    assert not SARValidator.validate_scene_structure(empty_dir)

    # Directory with manifest.safe
    safe_dir = tmp_path / "S1A_IW_GRDH_1SDV_20231015T061214_VALID.SAFE"
    safe_dir.mkdir()
    (safe_dir / "manifest.safe").touch()
    assert SARValidator.validate_scene_structure(safe_dir)

    # Directory with metadata.json
    json_dir = tmp_path / "custom_sar"
    json_dir.mkdir()
    (json_dir / "metadata.json").touch()
    assert SARValidator.validate_scene_structure(json_dir)


def test_sar_validator_polarizations():
    """Verify polarization list validation."""
    assert SARValidator.validate_polarizations(["VV", "VH"])
    assert SARValidator.validate_polarizations([PolarizationEnum.VV, PolarizationEnum.VH])
    assert SARValidator.validate_polarizations(["HH", "HV"])

    # Empty list fails
    assert not SARValidator.validate_polarizations([])
    with pytest.raises(ValidationError):
        SARValidator.validate_polarizations([], raise_error=True)

    # Invalid code
    assert not SARValidator.validate_polarizations(["INVALID_POL"])

    # Dual polarization requirement
    assert SARValidator.validate_polarizations(["VV", "VH"], require_dual_pol=True)
    assert not SARValidator.validate_polarizations(["VV"], require_dual_pol=True)


def test_sar_validator_metadata():
    """Verify SARValidator verifies SARSceneMetadata objects."""
    valid_meta = SARSceneMetadata(
        scene_id="S1A_IW_GRDH_TEST",
        acquisition_time=datetime.now(timezone.utc),
        polarizations=[PolarizationEnum.VV, PolarizationEnum.VH],
        footprint={"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]},
        pixel_spacing=10.0,
    )
    assert SARValidator.validate_metadata(valid_meta)


# ============================================================================
# Local SAR Loader Tests & Sample Fixture Verification
# ============================================================================


def test_local_sar_loader_sample_scene_fixture(sample_sar_json_path: Path, mock_sar_metadata: SARSceneMetadata):
    """Verify loading real sample fixture data/sample/sar/sample_scene.json."""
    assert sample_sar_json_path.exists()
    loader = LocalSARLoader()
    meta = loader.load_metadata(sample_sar_json_path)

    assert meta.scene_id == "SYNTHETIC_S1A_IW_GRDH_1SDV_20261103T061500_SYNTHETIC"
    assert meta.sensor_mode == "IW"
    assert meta.product_type == SARProductType.GRD
    assert meta.pixel_spacing == 10.0
    assert meta.calibration_constant == -83.0
    assert meta.pass_direction == "DESCENDING"
    assert meta.orbit_number == 53920
    assert PolarizationEnum.VV in meta.polarizations
    assert PolarizationEnum.VH in meta.polarizations
    assert meta.footprint["type"] == "Polygon"

    # Also verify mock_sar_metadata fixture matches loaded metadata
    assert mock_sar_metadata.scene_id == meta.scene_id
    assert mock_sar_metadata.pixel_spacing == meta.pixel_spacing


def test_local_sar_loader_synthetic_patch():
    """Verify synthetic radar patch generation has correct shape, dtype, and statistics."""
    loader = LocalSARLoader()
    patch = loader.generate_synthetic_patch(shape=(128, 128), mean_intensity=0.04, seed=123)

    assert patch.shape == (128, 128)
    assert patch.dtype == np.float32
    assert np.all(patch >= 0.0)
    assert 0.02 < np.mean(patch) < 0.08


def test_local_sar_loader_synthetic_patch_with_target_and_slick():
    """Verify bright target and dark oil slick injection into synthetic patch."""
    loader = LocalSARLoader()
    patch = loader.generate_synthetic_patch(
        shape=(128, 128),
        mean_intensity=0.05,
        add_target=True,
        add_slick=True,
        seed=42,
    )
    # Target peak should be significantly higher than background
    assert np.max(patch) >= 0.05 * 20.0
    # Minimum intensity inside slick should be lower than background mean
    assert np.min(patch) < 0.05


def test_local_sar_loader_metadata_json(tmp_path: Path):
    """Verify loading SARSceneMetadata from a temporary JSON file."""
    loader = LocalSARLoader(base_directory=tmp_path)
    meta_path = tmp_path / "metadata.json"

    sample_meta = {
        "scene_id": "S1A_IW_GRDH_1SDV_20231015T061214_SAMPLE",
        "acquisition_time": "2023-10-15T06:12:14+00:00",
        "sensor_mode": "IW",
        "polarizations": ["VV", "VH"],
        "product_type": "GRD",
        "footprint": {
            "type": "Polygon",
            "coordinates": [[[103.0, 1.0], [104.0, 1.0], [104.0, 2.0], [103.0, 2.0], [103.0, 1.0]]],
        },
        "pixel_spacing": 10.0,
        "calibration_constant": -83.0,
    }

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(sample_meta, f)

    meta = loader.load_metadata(meta_path)
    assert meta.scene_id == "S1A_IW_GRDH_1SDV_20231015T061214_SAMPLE"
    assert meta.pixel_spacing == 10.0
    assert len(meta.polarizations) == 2


def test_local_sar_loader_tile():
    """Verify loading a SARTile returns valid array and bounding box."""
    loader = LocalSARLoader()
    tile = loader.load_tile("simulated_scene", z=5, x=10, y=10, tile_size=128)
    assert tile.shape == (128, 128)
    assert tile.data is not None
    assert isinstance(tile.data, np.ndarray)


def test_local_sar_loader_nonexistent_path():
    """Verify loader raises DataIngestionError on nonexistent file."""
    loader = LocalSARLoader()
    with pytest.raises(DataIngestionError):
        loader.load_metadata("nonexistent_sar_granule_12345")


# ============================================================================
# Copernicus Data Space Client Tests
# ============================================================================


def test_copernicus_data_space_client_unconfigured():
    """Verify CDSE client behavior when credentials are missing."""
    client = CopernicusDataSpaceClient(client_id=None, client_secret=None)
    assert not client.is_configured

    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=2.0, max_lon=104.0)
    tr = TimestampRange(
        start_time=datetime(2026, 11, 1, tzinfo=timezone.utc),
        end_time=datetime(2026, 11, 2, tzinfo=timezone.utc),
    )
    assert client.search_scenes(bbox, tr) == []

    with pytest.raises(ClientNotConfiguredError):
        client.search_scenes(bbox, tr, raise_if_unconfigured=True)

    with pytest.raises(ClientNotConfiguredError):
        client.download_scene("S1A_TEST", "output/")


def test_copernicus_data_space_client_configured_stub():
    """Verify CDSE client raises explicit ClientUnimplementedError for stubbed remote operations."""
    client = CopernicusDataSpaceClient(client_id="mock_id", client_secret="mock_secret")
    assert client.is_configured

    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=2.0, max_lon=104.0)
    tr = TimestampRange(
        start_time=datetime(2026, 11, 1, tzinfo=timezone.utc),
        end_time=datetime(2026, 11, 2, tzinfo=timezone.utc),
    )

    with pytest.raises(ClientUnimplementedError) as exc_info:
        client.search_scenes(bbox, tr)
    assert "external API stub" in str(exc_info.value)

    with pytest.raises(ClientUnimplementedError) as exc_info:
        client.download_scene("S1A_IW_GRDH_TEST", "data/raw/")
    assert "external API stub" in str(exc_info.value)
