"""Unit tests for realistic synthetic SAR scene and feature generation (Plan 02-01)."""

import numpy as np
import pytest

from core.contracts.sar_contract import (
    OilSlickFeatureConfig,
    PolarizationEnum,
    SARProductType,
    SyntheticSceneConfig,
    VesselFeatureConfig,
)
from core.sar.synthetic.clutter import generate_sea_clutter, get_sea_state_means
from core.sar.synthetic.features import (
    inject_coastal_land,
    inject_oil_slicks,
    inject_vessel_targets,
)
from core.sar.synthetic.generator import SyntheticSARSceneGenerator
from core.sar.synthetic.scenarios import (
    get_coastal_patrol_scenario,
    get_strait_of_malacca_scenario,
)


# ============================================================================
# Sea Clutter Generation Tests
# ============================================================================


def test_sea_clutter_shapes_and_dtypes():
    """Verify generated sea clutter has correct array dimensions, dtype, and positive values."""
    shape = (256, 256)
    vv, vh = generate_sea_clutter(shape=shape, sea_state="moderate", seed=42)

    assert vv.shape == shape
    assert vh.shape == shape
    assert vv.dtype == np.float32
    assert vh.dtype == np.float32
    assert np.all(vv >= 0.0)
    assert np.all(vh >= 0.0)


def test_sea_clutter_physical_polarization_ratio():
    """Verify that VV backscatter is significantly higher than VH backscatter for ocean clutter."""
    vv, vh = generate_sea_clutter(shape=(512, 512), sea_state="moderate", seed=10)

    mean_vv = float(np.mean(vv))
    mean_vh = float(np.mean(vh))

    # VV should be 7 to 11 dB higher than VH in linear scale (factor of ~5 to 13)
    ratio = mean_vv / mean_vh
    ratio_db = 10.0 * np.log10(ratio)

    assert 7.0 <= ratio_db <= 11.5
    # Moderate sea VV mean should be close to 0.10 (-10 dB)
    assert 0.08 <= mean_vv <= 0.12


def test_sea_clutter_sea_states():
    """Verify that calm, moderate, and rough sea states yield monotonically increasing backscatter."""
    vv_calm, _ = generate_sea_clutter(shape=(256, 256), sea_state="calm", seed=1)
    vv_mod, _ = generate_sea_clutter(shape=(256, 256), sea_state="moderate", seed=1)
    vv_rough, _ = generate_sea_clutter(shape=(256, 256), sea_state="rough", seed=1)

    mean_calm = float(np.mean(vv_calm))
    mean_mod = float(np.mean(vv_mod))
    mean_rough = float(np.mean(vv_rough))

    assert mean_calm < mean_mod < mean_rough


def test_sea_clutter_speckle_variance():
    """Verify that multi-look intensity variance follows Gamma statistics Var(I) ~ mu^2 / L."""
    looks = 4.4
    vv, _ = generate_sea_clutter(shape=(512, 512), sea_state="moderate", looks=looks, seed=99)

    mean_val = float(np.mean(vv))
    var_val = float(np.var(vv))
    theoretical_var = (mean_val ** 2) / looks

    # Sample variance should be within 15% of theoretical multi-look variance
    assert np.isclose(var_val, theoretical_var, rtol=0.15)


# ============================================================================
# Feature Injection Tests
# ============================================================================


def test_inject_oil_slicks_damping_and_ground_truth():
    """Verify oil slick injection attenuates backscatter by expected dB damping ratio."""
    shape = (256, 256)
    vv, vh = generate_sea_clutter(shape=shape, sea_state="moderate", seed=42)
    original_mean_vv = float(np.mean(vv))

    slicks = [
        OilSlickFeatureConfig(
            row=128,
            col=128,
            major_axis_px=30,
            minor_axis_px=15,
            rotation_deg=0.0,
            damping_ratio_db=10.0,
            is_look_alike=False,
        )
    ]

    vv_out, vh_out, gt = inject_oil_slicks(vv.copy(), vh.copy(), slicks, pixel_spacing=10.0)

    # Center pixel should be attenuated by ~10 dB (factor of ~0.10)
    center_val = vv_out[128, 128]
    assert center_val < original_mean_vv * 0.25

    # Ground truth entry verification
    assert len(gt) == 1
    assert gt[0]["slick_id"] == "SLICK_001"
    assert gt[0]["area_sq_km"] > 0.0
    assert gt[0]["damping_ratio_db"] == 10.0
    assert gt[0]["is_look_alike"] is False

    # Bounding box sanity check [min_r, min_c, max_r, max_c]
    bbox = gt[0]["pixel_bbox"]
    assert bbox[0] <= 128 <= bbox[2]
    assert bbox[1] <= 128 <= bbox[3]


def test_inject_vessel_targets_high_rcs_and_depolarization():
    """Verify vessel targets inject strong corner-reflector peaks in both VV and VH."""
    shape = (256, 256)
    vv, vh = generate_sea_clutter(shape=shape, sea_state="moderate", seed=42)
    mean_clutter_vv = float(np.mean(vv))
    mean_clutter_vh = float(np.mean(vh))

    vessels = [
        VesselFeatureConfig(
            row=100,
            col=100,
            length_m=60.0,
            beam_m=12.0,
            heading_deg=45.0,
            rcs_multiplier=25.0,
        )
    ]

    vv_out, vh_out, gt = inject_vessel_targets(vv.copy(), vh.copy(), vessels, pixel_spacing=10.0)

    # Peak intensity at vessel position should exceed background clutter by >= 15x
    assert vv_out[100, 100] >= mean_clutter_vv * 18.0
    assert vh_out[100, 100] >= mean_clutter_vh * 20.0

    # Ground truth verification
    assert len(gt) == 1
    assert gt[0]["target_id"] == "VESSEL_001"
    assert gt[0]["length_m"] == 60.0
    assert gt[0]["heading_deg"] == 45.0


def test_inject_coastal_land():
    """Verify coastal land injection produces rough high-backscatter terrain and boolean mask."""
    shape = (128, 128)
    vv, vh = generate_sea_clutter(shape=shape, sea_state="calm", seed=42)

    vv_land, vh_land, land_mask = inject_coastal_land(vv.copy(), vh.copy(), shape=shape)

    assert land_mask.shape == shape
    assert land_mask.dtype == bool
    assert np.any(land_mask)  # Land pixels exist
    assert not np.all(land_mask)  # Ocean pixels exist

    # Land average intensity should be higher than calm sea clutter
    assert np.mean(vv_land[land_mask]) > np.mean(vv_land[~land_mask])


# ============================================================================
# Generator & Determinism Tests
# ============================================================================


def test_synthetic_sar_scene_generator_determinism():
    """Verify that generating a scene with the same seed produces bit-for-bit identical rasters."""
    config = SyntheticSceneConfig(
        scene_id="DETERMINISTIC_TEST_SCENE",
        dimensions=(128, 128),
        seed=12345,
        vessels=[VesselFeatureConfig(row=50, col=50, length_m=40.0)],
        slicks=[OilSlickFeatureConfig(row=80, col=80, major_axis_px=20, minor_axis_px=10)],
    )

    scene1 = SyntheticSARSceneGenerator.generate(config)
    scene2 = SyntheticSARSceneGenerator.generate(config)

    np.testing.assert_array_equal(scene1.vv_intensity, scene2.vv_intensity)
    np.testing.assert_array_equal(scene1.vh_intensity, scene2.vh_intensity)

    # Different seed produces different arrays
    config_diff = config.model_copy(update={"seed": 99999})
    scene3 = SyntheticSARSceneGenerator.generate(config_diff)
    assert not np.array_equal(scene1.vv_intensity, scene3.vv_intensity)


def test_synthetic_sar_scene_metadata_and_simulated_flag():
    """Verify that generated metadata is valid, marked is_simulated=True, and contains CRS coords."""
    config = SyntheticSceneConfig(
        scene_id="SYNTHETIC_S1_TEST",
        dimensions=(256, 256),
        center_lat=1.30,
        center_lon=103.80,
        seed=42,
    )

    scene = SyntheticSARSceneGenerator.generate(config)

    assert scene.metadata.scene_id == "SYNTHETIC_S1_TEST"
    assert scene.metadata.is_simulated is True
    assert scene.metadata.sensor_mode == "IW"
    assert scene.metadata.product_type == SARProductType.GRD
    assert PolarizationEnum.VV in scene.metadata.polarizations
    assert PolarizationEnum.VH in scene.metadata.polarizations
    assert scene.shape == (256, 256)
    assert scene.pixel_spacing == 10.0


# ============================================================================
# Canonical Scenarios Tests
# ============================================================================


def test_strait_of_malacca_scenario():
    """Verify generation of canonical Strait of Malacca shipping lane scenario."""
    config = get_strait_of_malacca_scenario()
    assert config.sea_state == "moderate"
    assert len(config.vessels) == 6
    assert len(config.slicks) == 2

    scene = SyntheticSARSceneGenerator.generate(config)

    assert scene.shape == (512, 512)
    assert len(scene.ground_truth.vessel_targets) == 6
    assert len(scene.ground_truth.oil_slicks) == 2
    assert scene.metadata.is_simulated is True

    # Check geographic coordinates are present on ground truth targets
    for v in scene.ground_truth.vessel_targets:
        assert "center_lat" in v
        assert "center_lon" in v
        assert 1.0 < v["center_lat"] < 1.5

    for s in scene.ground_truth.oil_slicks:
        assert "center_lat" in s
        assert "center_lon" in s
        assert 1.0 < s["center_lat"] < 1.5


def test_coastal_patrol_scenario():
    """Verify generation of canonical Coastal Patrol scenario with coastal land boundary."""
    config = get_coastal_patrol_scenario()
    assert config.sea_state == "calm"
    assert config.has_land is True
    assert len(config.vessels) == 4
    assert len(config.slicks) == 1

    scene = SyntheticSARSceneGenerator.generate(config)

    assert scene.shape == (512, 512)
    assert scene.land_mask is not None
    assert np.any(scene.land_mask)
    assert len(scene.ground_truth.vessel_targets) == 4
    assert len(scene.ground_truth.oil_slicks) == 1
    assert scene.ground_truth.has_land is True
