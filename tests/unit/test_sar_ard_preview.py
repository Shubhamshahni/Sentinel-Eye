"""Unit tests for Analysis-Ready Data (ARD) container, georeferencing, and visual preview generator.

Covers:
- ARD scene container initialization, validation, and metadata preservation.
- Coordinate projection round-trip (pixel_to_geo and geo_to_pixel).
- Localized multi-channel patch extraction with edge padding.
- Disk serialization (bands.npz + metadata.json) and lossless reconstruction.
- False-color 8-bit RGB preview generation and Pillow PNG writing.
- Radiometric feature contrast verification (open sea vs oil slicks vs vessels vs land).
- End-to-end integration with synthetic scene generator and preprocessing pipeline.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pytest
from PIL import Image

from core.contracts.sar_contract import (
    ARDMetadata,
    SARProductType,
    SARSceneMetadata,
    SyntheticGroundTruth,
    SyntheticSceneConfig,
    VesselFeatureConfig,
    OilSlickFeatureConfig,
)
from core.contracts.types import BoundingBox, PolarizationEnum
from core.sar.ard import AnalysisReadySARScene, compute_band_stats
from core.sar.preprocessing.pipeline import SyntheticSARPreprocessor
from core.sar.preview import (
    SARPreviewGenerator,
    generate_rgb_array,
    save_preview_png,
)
from core.sar.synthetic.generator import SyntheticSARSceneGenerator


@pytest.fixture
def sample_ard_scene() -> AnalysisReadySARScene:
    """Create a deterministic synthetic ARD scene for testing."""
    h, w = 128, 128
    # Open sea baseline: VV ~ -14 dB, VH ~ -26 dB, ratio ~ 12 dB
    vv = np.full((h, w), -14.0, dtype=np.float32)
    vh = np.full((h, w), -26.0, dtype=np.float32)

    # Inject oil slick: 20x20 patch at (30:50, 30:50), damped returns
    vv[30:50, 30:50] = -26.0
    vh[30:50, 30:50] = -34.0

    # Inject vessel: 4x4 bright target at (80:84, 80:84), high returns
    vv[80:84, 80:84] = 5.0
    vh[80:84, 80:84] = 2.0

    # Land boundary: 10 columns on left (0:10)
    valid_mask = np.ones((h, w), dtype=bool)
    valid_mask[:, :10] = False
    vv[:, :10] = np.nan
    vh[:, :10] = np.nan

    ratio = vv - vh

    bbox = BoundingBox(
        min_lat=1.20,
        min_lon=103.80,
        max_lat=1.30,
        max_lon=103.90,
    )

    metadata = SARSceneMetadata(
        scene_id="TEST_ARD_SCENE_001",
        acquisition_time=datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc),
        sensor_mode="IW",
        polarizations=[PolarizationEnum.VV, PolarizationEnum.VH],
        product_type=SARProductType.ARD,
        footprint=bbox.to_geojson_polygon(),
        pixel_spacing=10.0,
        is_simulated=True,
    )

    ground_truth = SyntheticGroundTruth(
        scene_id="TEST_ARD_SCENE_001",
        vessel_targets=[{"center_pixel": [82, 82]}],
        oil_slicks=[{"center_pixel": [40, 40]}],
        has_land=True,
    )

    bands = {
        "VV_dB": vv,
        "VH_dB": vh,
        "ratio_dB": ratio,
        "valid_mask": valid_mask,
    }

    return AnalysisReadySARScene(
        scene_id="TEST_ARD_SCENE_001",
        acquisition_time=datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc),
        crs="EPSG:4326",
        bbox=bbox,
        shape=(h, w),
        pixel_spacing=10.0,
        bands=bands,
        metadata=metadata,
        ground_truth=ground_truth,
        is_simulated=True,
        extra_properties={"test_key": "test_val"},
    )


# ============================================================================
# Task 1 & 2: ARD Container & Georeferencing Tests
# ============================================================================


def test_ard_scene_initialization(sample_ard_scene: AnalysisReadySARScene):
    """Verify ARD scene attributes, dimension checks, and automated band stats."""
    assert sample_ard_scene.scene_id == "TEST_ARD_SCENE_001"
    assert sample_ard_scene.shape == (128, 128)
    assert sample_ard_scene.height == 128
    assert sample_ard_scene.width == 128
    assert sample_ard_scene.pixel_spacing == 10.0
    assert sample_ard_scene.crs == "EPSG:4326"
    assert sample_ard_scene.is_simulated is True

    # Check bands
    assert "VV_dB" in sample_ard_scene.bands
    assert "VH_dB" in sample_ard_scene.bands
    assert "ratio_dB" in sample_ard_scene.bands
    assert "valid_mask" in sample_ard_scene.bands

    # Check automatically computed band_stats
    stats = sample_ard_scene.band_stats
    assert "VV_dB" in stats
    assert "mean" in stats["VV_dB"]
    assert "std" in stats["VV_dB"]
    assert "min" in stats["VV_dB"]
    assert "max" in stats["VV_dB"]
    # Check that NaNs did not pollute statistics
    assert not np.isnan(stats["VV_dB"]["mean"])
    assert not np.isnan(stats["VH_dB"]["mean"])


def test_ard_dimension_mismatch_raises():
    """Verify ValueError is raised if a band shape does not match scene shape."""
    bbox = BoundingBox(min_lat=0, min_lon=0, max_lat=1, max_lon=1)
    bands = {
        "VV_dB": np.zeros((10, 10), dtype=np.float32),
        "VH_dB": np.zeros((10, 20), dtype=np.float32),  # Mismatch
        "ratio_dB": np.zeros((10, 10), dtype=np.float32),
        "valid_mask": np.ones((10, 10), dtype=bool),
    }
    with pytest.raises(ValueError, match="does not match scene shape"):
        AnalysisReadySARScene(
            scene_id="MISMATCH_TEST",
            acquisition_time=datetime.now(timezone.utc),
            bbox=bbox,
            shape=(10, 10),
            bands=bands,
        )


def test_georeferencing_round_trip(sample_ard_scene: AnalysisReadySARScene):
    """Verify pixel_to_geo and geo_to_pixel conversion round-trips accurately."""
    scene = sample_ard_scene
    h, w = scene.shape

    test_pixels = [
        (0, 0),
        (h - 1, w - 1),
        (h // 2, w // 2),
        (25, 60),
        (88, 12),
    ]

    for r, c in test_pixels:
        lat, lon = scene.pixel_to_geo(r, c)

        # Coordinate must fall strictly within scene bounding box
        assert scene.bbox.min_lat <= lat <= scene.bbox.max_lat
        assert scene.bbox.min_lon <= lon <= scene.bbox.max_lon

        # Reverse mapping must return exact pixel indices
        r_rec, c_rec = scene.geo_to_pixel(lat, lon)
        assert r_rec == r
        assert c_rec == c

        # Reconstructed coordinate round-trip error < 1e-5 degrees
        lat_rec, lon_rec = scene.pixel_to_geo(r_rec, c_rec)
        assert abs(lat - lat_rec) < 1e-7
        assert abs(lon - lon_rec) < 1e-7


def test_geo_to_pixel_clamping(sample_ard_scene: AnalysisReadySARScene):
    """Verify clamping behavior for coordinates outside bounding box."""
    scene = sample_ard_scene
    # Far North-West point (above max_lat and left of min_lon)
    far_lat = scene.bbox.max_lat + 1.0
    far_lon = scene.bbox.min_lon - 1.0

    r_unclamped, c_unclamped = scene.geo_to_pixel(far_lat, far_lon, clamp=False)
    assert r_unclamped < 0
    assert c_unclamped < 0

    r_clamped, c_clamped = scene.geo_to_pixel(far_lat, far_lon, clamp=True)
    assert r_clamped == 0
    assert c_clamped == 0


def test_patch_extraction_interior(sample_ard_scene: AnalysisReadySARScene):
    """Verify interior patch extraction without boundary clipping."""
    patch = sample_ard_scene.extract_patch(center_row=64, center_col=64, patch_size=32)
    assert patch.shape == (3, 32, 32)
    assert patch.dtype == np.float32

    # Verify channel ordering matches ['VV_dB', 'VH_dB', 'ratio_dB']
    expected_vv = sample_ard_scene.bands["VV_dB"][64 - 16 : 64 + 16, 64 - 16 : 64 + 16]
    np.testing.assert_array_equal(patch[0], expected_vv)


def test_patch_extraction_boundary_padding(sample_ard_scene: AnalysisReadySARScene):
    """Verify patch extraction near image boundaries pads correctly."""
    # Center at (2, 2) with patch_size=16 requires left & top padding
    patch = sample_ard_scene.extract_patch(
        center_row=2, center_col=2, patch_size=16, pad_value=-999.0
    )
    assert patch.shape == (3, 16, 16)

    # Half is 8 -> r_start = -6. Pixels [0:6] in patch should be padded with -999.0
    assert np.all(patch[:, :6, :] == -999.0)
    assert np.all(patch[:, :, :6] == -999.0)


def test_patch_extraction_custom_channels(sample_ard_scene: AnalysisReadySARScene):
    """Verify patch extraction with specific channel names."""
    patch = sample_ard_scene.extract_patch(
        center_row=50,
        center_col=50,
        patch_size=32,
        channels=["VV_dB", "valid_mask"],
    )
    assert patch.shape == (2, 32, 32)


# ============================================================================
# Task 2: Serialization & Deserialization Tests
# ============================================================================


def test_ard_disk_serialization_round_trip(sample_ard_scene: AnalysisReadySARScene, tmp_path: Path):
    """Verify complete save and load round-trip with lossless array restoration."""
    save_dir = tmp_path / "saved_ard_scene"
    saved_path = sample_ard_scene.save(save_dir)

    assert saved_path.exists()
    assert (saved_path / "bands.npz").exists()
    assert (saved_path / "metadata.json").exists()

    # Reconstruct from disk
    loaded_scene = AnalysisReadySARScene.load(saved_path)

    assert loaded_scene.scene_id == sample_ard_scene.scene_id
    assert loaded_scene.shape == sample_ard_scene.shape
    assert loaded_scene.pixel_spacing == sample_ard_scene.pixel_spacing
    assert loaded_scene.crs == sample_ard_scene.crs
    assert loaded_scene.is_simulated == sample_ard_scene.is_simulated
    assert loaded_scene.bbox.to_tuple() == sample_ard_scene.bbox.to_tuple()

    # Verify lossless band array preservation (including NaNs and boolean masks)
    for band_name in sample_ard_scene.bands:
        orig_arr = sample_ard_scene.bands[band_name]
        loaded_arr = loaded_scene.bands[band_name]
        assert loaded_arr.dtype == orig_arr.dtype
        np.testing.assert_array_equal(loaded_arr, orig_arr)

    # Verify metadata and ground truth preservation
    assert loaded_scene.ground_truth is not None
    assert len(loaded_scene.ground_truth.vessel_targets) == 1
    assert len(loaded_scene.ground_truth.oil_slicks) == 1
    assert loaded_scene.extra_properties.get("test_key") == "test_val"


def test_ard_load_missing_files_raises(tmp_path: Path):
    """Verify FileNotFoundError is raised if npz or json is missing."""
    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()

    with pytest.raises(FileNotFoundError, match="Missing metadata.json"):
        AnalysisReadySARScene.load(empty_dir)

    # Create dummy metadata.json without bands.npz
    (empty_dir / "metadata.json").write_text("{}", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="Missing bands.npz"):
        AnalysisReadySARScene.load(empty_dir)


# ============================================================================
# Task 3: False-Color Visual Preview Generator Tests
# ============================================================================


def test_preview_rgb_array_generation(sample_ard_scene: AnalysisReadySARScene):
    """Verify RGB preview array generation dimensions, dtype, and radiometric contrast."""
    rgb = SARPreviewGenerator.generate_rgb_array(sample_ard_scene)

    assert rgb.shape == (128, 128, 3)
    assert rgb.dtype == np.uint8

    # 1. Open sea region (e.g. at (100, 100))
    # Open sea should have higher Blue than Red and Green (marine cyan tone)
    sea_pixel = rgb[100, 100]
    r_sea, g_sea, b_sea = int(sea_pixel[0]), int(sea_pixel[1]), int(sea_pixel[2])
    assert b_sea > g_sea, f"Open sea expected higher blue than green, got RGB: {sea_pixel}"

    # 2. Oil slick region (at (40, 40))
    # Oil slick should be dark navy / black (red and green ~ 0, blue lower than sea)
    slick_pixel = rgb[40, 40]
    r_slick, g_slick, b_slick = int(slick_pixel[0]), int(slick_pixel[1]), int(slick_pixel[2])
    assert r_slick < 30 and g_slick < 30, f"Oil slick expected low red and green, got: {slick_pixel}"
    assert b_slick < b_sea, f"Oil slick blue ({b_slick}) should be lower than open sea blue ({b_sea})"
    assert (r_slick + g_slick + b_slick) < (r_sea + g_sea + b_sea) / 2, (
        f"Oil slick total brightness should be less than half of open sea, got slick={slick_pixel}, sea={sea_pixel}"
    )

    # 3. Bright vessel target (at (82, 82))
    # Vessel should have high Red and high Green (bright yellow/white)
    vessel_pixel = rgb[82, 82]
    r_vessel, g_vessel = int(vessel_pixel[0]), int(vessel_pixel[1])
    assert r_vessel >= 250 and g_vessel >= 250, (
        f"Vessel target expected bright yellow/white, got: {vessel_pixel}"
    )

    # 4. Masked Land region (at row 50, col 5)
    # Masked land should match DEFAULT_LAND_COLOR (140, 110, 80)
    land_pixel = rgb[50, 5]
    np.testing.assert_array_equal(land_pixel, np.array([140, 110, 80], dtype=np.uint8))


def test_save_preview_png(sample_ard_scene: AnalysisReadySARScene, tmp_path: Path):
    """Verify Pillow PNG creation, dimensions, format, and embedded metadata."""
    png_path = tmp_path / "previews" / "test_preview.png"
    result_path = save_preview_png(sample_ard_scene, png_path)

    assert result_path.exists()
    assert result_path.is_file()

    with Image.open(result_path) as img:
        assert img.format == "PNG"
        assert img.size == (128, 128)  # (width, height)
        assert img.mode == "RGB"

        # Verify embedded metadata tags in PNG chunks
        info = img.info
        assert "scene_id" in info
        assert info["scene_id"] == "TEST_ARD_SCENE_001"
        assert "Notice" in info
        assert "SYNTHETIC RADAR DATA" in info["Notice"]


# ============================================================================
# End-to-End Pipeline Integration Test
# ============================================================================


def test_e2e_synthetic_to_ard_pipeline(tmp_path: Path):
    """Verify complete flow: Synthetic Generator -> Preprocessor -> ARD -> Preview PNG."""
    # 1. Generate realistic synthetic scene with vessels, oil slick, and coastal land
    config = SyntheticSceneConfig(
        scene_id="E2E_SYNTHETIC_ARD_01",
        dimensions=(128, 128),
        center_lat=1.25,
        center_lon=103.85,
        sea_state="moderate",
        has_land=True,
        vessels=[
            VesselFeatureConfig(row=70, col=70, length_m=60.0, beam_m=12.0, rcs_multiplier=25.0)
        ],
        slicks=[
            OilSlickFeatureConfig(row=35, col=80, major_axis_px=15, minor_axis_px=8, damping_ratio_db=12.0)
        ],
        seed=123,
    )
    generator = SyntheticSARSceneGenerator()
    raw_scene = generator.generate(config)

    # 2. Run Preprocessor
    preprocessor = SyntheticSARPreprocessor()
    prep_result = preprocessor.preprocess(raw_scene)

    # 3. Encapsulate into AnalysisReadySARScene
    ard_scene = AnalysisReadySARScene.from_preprocessed(prep_result)
    assert ard_scene.scene_id == "E2E_SYNTHETIC_ARD_01"
    assert ard_scene.shape == (128, 128)
    assert ard_scene.is_simulated is True
    assert ard_scene.ground_truth is not None

    # Check that normalized bands were preserved
    assert "VV_normalized" in ard_scene.bands
    assert "VH_normalized" in ard_scene.bands
    assert "ratio_normalized" in ard_scene.bands

    # 4. Extract localized patch centered on vessel
    patch = ard_scene.extract_patch(center_row=70, center_col=70, patch_size=32)
    assert patch.shape == (3, 32, 32)

    # 5. Georeference check
    lat_ves, lon_ves = ard_scene.pixel_to_geo(70, 70)
    r_ves, c_ves = ard_scene.geo_to_pixel(lat_ves, lon_ves)
    assert r_ves == 70
    assert c_ves == 70

    # 6. Save and Reload ARD
    ard_dir = tmp_path / "e2e_ard"
    ard_scene.save(ard_dir)
    reloaded_scene = AnalysisReadySARScene.load(ard_dir)
    assert reloaded_scene.scene_id == ard_scene.scene_id

    # 7. Generate Preview PNG
    png_file = tmp_path / "e2e_preview.png"
    ard_scene.save_preview(png_file)
    assert png_file.exists()

    with Image.open(png_file) as img:
        assert img.size == (128, 128)
        assert img.mode == "RGB"
