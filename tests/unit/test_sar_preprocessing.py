"""Unit tests for Practical Radar Preprocessing & Noise Reduction Engine (Plan 02-02)."""

import numpy as np
import pytest

from core.contracts.sar_contract import (
    OilSlickFeatureConfig,
    SyntheticSceneConfig,
    VesselFeatureConfig,
)
from core.errors import ClientUnimplementedError
from core.sar.preprocessing.base import (
    PreprocessedSARResult,
    SARPreprocessorConfig,
    SARPreprocessorProtocol,
    Sentinel1SafeAdapterStub,
    SpeckleFilterType,
)
from core.sar.preprocessing.calibration import (
    S1_NESZ_FLOOR_VH_DB,
    S1_NESZ_FLOOR_VV_DB,
    apply_noise_floor_clipping,
    decibel_to_linear,
    linear_to_decibel,
)
from core.sar.preprocessing.masking import (
    apply_land_mask,
    compute_polarimetric_difference,
    create_valid_mask,
    normalize_to_range,
)
from core.sar.preprocessing.pipeline import SyntheticSARPreprocessor
from core.sar.preprocessing.speckle import lee_filter
from core.sar.synthetic.clutter import generate_sea_clutter
from core.sar.synthetic.features import inject_oil_slicks, inject_vessel_targets
from core.sar.synthetic.generator import SyntheticSARSceneGenerator
from core.sar.synthetic.scenarios import (
    get_coastal_patrol_scenario,
    get_strait_of_malacca_scenario,
)


# ============================================================================
# Protocol, Config & Adapter Stub Tests
# ============================================================================


def test_preprocessor_protocol_adherence():
    """Verify SyntheticSARPreprocessor implements SARPreprocessorProtocol."""
    preprocessor = SyntheticSARPreprocessor()
    assert isinstance(preprocessor, SARPreprocessorProtocol)


def test_preprocessor_config_validation():
    """Verify SARPreprocessorConfig defaults and validation checks."""
    config = SARPreprocessorConfig()
    assert config.filter_type == SpeckleFilterType.LEE
    assert config.window_size == 5
    assert config.equivalent_looks == 4.4
    assert config.clip_db_bounds == (-35.0, 15.0)
    assert config.apply_land_mask is True
    assert config.apply_noise_floor is True

    # Even window size must raise ValueError
    with pytest.raises(ValueError, match="window_size must be an odd integer"):
        SARPreprocessorConfig(window_size=4)

    # Inverted clip bounds must raise ValueError
    with pytest.raises(ValueError, match="clip_db_bounds min .* must be strictly less than max"):
        SARPreprocessorConfig(clip_db_bounds=(10.0, -10.0))


def test_sentinel1_safe_adapter_stub_raises():
    """Verify Sentinel1SafeAdapterStub raises ClientUnimplementedError with clear explanation."""
    stub = Sentinel1SafeAdapterStub()
    with pytest.raises(ClientUnimplementedError) as exc_info:
        stub.preprocess(raw_scene=None)

    assert "Sentinel-1 SAFE archive ingestion and radiometric LUT calibration" in str(exc_info.value)
    assert exc_info.value.details["adapter"] == "Sentinel1SafeAdapterStub"

    # process alias must also raise
    with pytest.raises(ClientUnimplementedError):
        stub.process(raw_scene=None)


# ============================================================================
# Decibel Scaling & Noise Floor Clipping Tests
# ============================================================================


def test_linear_to_decibel_known_values():
    """Verify decibel conversion produces mathematically exact known values."""
    linear = np.array([0.001, 0.01, 0.1, 1.0, 10.0, 100.0], dtype=np.float32)
    db = linear_to_decibel(linear, epsilon=0.0)

    expected_db = np.array([-30.0, -20.0, -10.0, 0.0, 10.0, 20.0], dtype=np.float32)
    np.testing.assert_allclose(db, expected_db, atol=1e-5)


def test_decibel_linear_round_trip():
    """Verify high-precision round-trip conversion between decibels and linear intensity."""
    # Test canonical values from acceptance criteria: 0.1 (-10 dB) and 1.0 (0 dB) with default epsilon
    canonical_linear = np.array([0.1, 1.0], dtype=np.float32)
    canonical_db = linear_to_decibel(canonical_linear, epsilon=1e-7)
    reconstructed_linear = decibel_to_linear(canonical_db)
    reconstructed_db = linear_to_decibel(reconstructed_linear, epsilon=1e-7)

    # Acceptance criteria: round-trip error < 10^-5 dB
    np.testing.assert_allclose(canonical_db, np.array([-10.0, 0.0], dtype=np.float32), atol=1e-5)
    np.testing.assert_allclose(reconstructed_db, canonical_db, atol=1e-5)
    np.testing.assert_allclose(reconstructed_linear, canonical_linear, atol=1e-5)

    # Wide range round-trip with epsilon=0.0
    test_dbs = np.array([-35.0, -25.0, -10.0, -3.0, 0.0, 5.0, 15.0], dtype=np.float32)
    wide_linear = decibel_to_linear(test_dbs)
    wide_reconstructed_db = linear_to_decibel(wide_linear, epsilon=0.0)
    np.testing.assert_allclose(wide_reconstructed_db, test_dbs, atol=1e-5)


def test_linear_to_decibel_numerical_stability():
    """Verify linear_to_decibel handles 0.0 and negative inputs safely without NaN or -inf."""
    zeros = np.zeros((10, 10), dtype=np.float32)
    negatives = np.full((10, 10), -5.0, dtype=np.float32)

    db_zeros = linear_to_decibel(zeros, epsilon=1e-7)
    db_negatives = linear_to_decibel(negatives, epsilon=1e-7)

    # 10 * log10(1e-7) = -70.0 dB
    assert np.all(np.isfinite(db_zeros))
    assert np.all(np.isfinite(db_negatives))
    np.testing.assert_allclose(db_zeros, -70.0, atol=1e-4)
    np.testing.assert_allclose(db_negatives, -70.0, atol=1e-4)


def test_apply_noise_floor_clipping():
    """Verify noise floor clipping clamps signal at Sentinel-1 NESZ thresholds."""
    # Sub-floor values
    db_vv = np.array([-30.0, -26.0, -24.0, -15.0, 0.0], dtype=np.float32)
    db_vh = np.array([-35.0, -31.0, -29.0, -20.0, -5.0], dtype=np.float32)

    vv_clipped = apply_noise_floor_clipping(db_vv, polarization="VV")
    vh_clipped = apply_noise_floor_clipping(db_vh, polarization="VH")

    assert np.all(vv_clipped >= S1_NESZ_FLOOR_VV_DB)
    assert np.all(vh_clipped >= S1_NESZ_FLOOR_VH_DB)
    assert vv_clipped[0] == S1_NESZ_FLOOR_VV_DB  # -30.0 -> -24.0
    assert vv_clipped[3] == -15.0  # -15.0 unchanged
    assert vh_clipped[0] == S1_NESZ_FLOOR_VH_DB  # -35.0 -> -29.0
    assert vh_clipped[3] == -20.0  # -20.0 unchanged


# ============================================================================
# Adaptive Lee Speckle Filter Tests
# ============================================================================


def test_lee_filter_clutter_variance_reduction():
    """Verify Lee filter reduces intensity variance in homogeneous open water clutter by > 40%."""
    shape = (256, 256)
    vv, _ = generate_sea_clutter(shape=shape, sea_state="moderate", looks=4.4, seed=42)

    filtered = lee_filter(vv, window_size=5, looks=4.4)

    raw_var = float(np.var(vv))
    filtered_var = float(np.var(filtered))
    variance_reduction = (raw_var - filtered_var) / raw_var

    # Theoretical reduction for 5x5 window in homogeneous clutter is > 60-80%
    assert variance_reduction > 0.40, f"Variance reduction was only {variance_reduction:.2%}"

    # Mean intensity must be preserved within 1%
    assert np.isclose(np.mean(filtered), np.mean(vv), rtol=0.01)


def test_lee_filter_vessel_peak_preservation():
    """Verify vessel peak intensity is preserved within >= 95% of original peak value."""
    shape = (128, 128)
    vv, vh = generate_sea_clutter(shape=shape, sea_state="moderate", seed=42)

    # 1. Compact vessel target (25m length): peak preservation >= 95%
    vessels = [
        VesselFeatureConfig(
            row=64,
            col=64,
            length_m=25.0,
            beam_m=8.0,
            heading_deg=0.0,
            rcs_multiplier=25.0,
        )
    ]
    vv_target, vh_target, _ = inject_vessel_targets(vv.copy(), vh.copy(), vessels, pixel_spacing=10.0)

    peak_orig = vv_target[64, 64]
    vv_filtered = lee_filter(vv_target, window_size=5, looks=4.4)
    peak_filtered = vv_filtered[64, 64]

    preservation_ratio = peak_filtered / peak_orig
    assert preservation_ratio >= 0.95, f"Compact vessel peak preserved only {preservation_ratio:.2%}"

    # 2. Point target / corner reflector: peak preservation >= 98%
    vv_point = vv.copy()
    vv_point[32, 32] = 10.0
    vv_pt_filtered = lee_filter(vv_point, window_size=5, looks=4.4)
    point_ratio = vv_pt_filtered[32, 32] / 10.0
    assert point_ratio >= 0.98, f"Point target preserved only {point_ratio:.2%}"

    # 3. Extended vessel target (50m length): peak preservation >= 92%
    ext_vessels = [
        VesselFeatureConfig(
            row=64,
            col=64,
            length_m=50.0,
            beam_m=10.0,
            heading_deg=0.0,
            rcs_multiplier=25.0,
        )
    ]
    vv_ext, vh_ext, _ = inject_vessel_targets(vv.copy(), vh.copy(), ext_vessels, pixel_spacing=10.0)
    ext_orig = vv_ext[64, 64]
    vv_ext_filtered = lee_filter(vv_ext, window_size=5, looks=4.4)
    ext_ratio = vv_ext_filtered[64, 64] / ext_orig
    assert ext_ratio >= 0.92, f"Extended vessel peak preserved only {ext_ratio:.2%}"


def test_lee_filter_slick_contrast_preservation():
    """Verify oil slick damping contrast is preserved after Lee filtering."""
    shape = (128, 128)
    vv, vh = generate_sea_clutter(shape=shape, sea_state="moderate", seed=42)

    slicks = [
        OilSlickFeatureConfig(
            row=64,
            col=64,
            major_axis_px=25,
            minor_axis_px=15,
            rotation_deg=0.0,
            damping_ratio_db=10.0,
            is_look_alike=False,
        )
    ]
    vv_slick, vh_slick, _ = inject_oil_slicks(vv, vh, slicks, pixel_spacing=10.0)

    vv_filtered = lee_filter(vv_slick, window_size=5, looks=4.4)

    # Center slick intensity should remain strongly damped compared to ocean background
    clutter_mean = np.mean(vv_filtered[:30, :30])
    slick_center = vv_filtered[64, 64]

    # 10 dB damping corresponds to a factor of ~0.10
    assert slick_center < clutter_mean * 0.25


def test_lee_filter_input_validation():
    """Verify lee_filter validates window size, looks, and dimensions."""
    arr = np.ones((64, 64), dtype=np.float32)

    # Even window size
    with pytest.raises(ValueError, match="window_size must be an odd integer"):
        lee_filter(arr, window_size=4)

    # Window size < 3
    with pytest.raises(ValueError, match="window_size must be an odd integer >= 3"):
        lee_filter(arr, window_size=1)

    # Negative looks
    with pytest.raises(ValueError, match="looks must be strictly positive"):
        lee_filter(arr, looks=-1.0)

    # Non-2D array
    with pytest.raises(ValueError, match="intensity_raster must be 2-dimensional"):
        lee_filter(np.ones((64,), dtype=np.float32))


# ============================================================================
# Masking & Normalization Tests
# ============================================================================


def test_apply_land_mask():
    """Verify land pixels are replaced with fill_value and ocean pixels are preserved."""
    raster = np.full((10, 10), 5.0, dtype=np.float32)
    land_mask = np.zeros((10, 10), dtype=bool)
    land_mask[:5, :] = True  # Top half is land

    masked = apply_land_mask(raster, land_mask, fill_value=np.nan)

    assert np.all(np.isnan(masked[:5, :]))
    assert np.all(masked[5:, :] == 5.0)

    # None mask returns copy unchanged
    unmasked = apply_land_mask(raster, None)
    np.testing.assert_array_equal(unmasked, raster)


def test_create_valid_mask():
    """Verify valid marine mask combines land mask and invalid flags."""
    shape = (10, 10)
    land_mask = np.zeros(shape, dtype=bool)
    land_mask[0:3, :] = True

    invalid_mask = np.zeros(shape, dtype=bool)
    invalid_mask[:, 8:10] = True

    valid = create_valid_mask(shape, land_mask=land_mask, invalid_mask=invalid_mask)

    assert not valid[0, 0]  # Land
    assert not valid[5, 9]  # Invalid
    assert valid[5, 5]  # Ocean valid
    assert np.sum(valid) == 7 * 8  # 56 valid pixels


def test_compute_polarimetric_difference():
    """Verify polarimetric difference accurately computes VV_dB - VH_dB."""
    vv_db = np.array([[ -10.0, -15.0 ], [ -5.0, 0.0 ]], dtype=np.float32)
    vh_db = np.array([[ -20.0, -22.0 ], [ -15.0, -10.0 ]], dtype=np.float32)

    ratio = compute_polarimetric_difference(vv_db, vh_db)

    expected = np.array([[ 10.0, 7.0 ], [ 10.0, 10.0 ]], dtype=np.float32)
    np.testing.assert_allclose(ratio, expected, atol=1e-5)


def test_normalize_to_range_bounds_and_fill():
    """Verify min-max normalization strictly bounds values to [0.0, 1.0] and handles masks."""
    data = np.array([[-30.0, -15.0], [0.0, 10.0]], dtype=np.float32)
    valid_mask = np.array([[True, True], [True, False]])

    normalized = normalize_to_range(
        data,
        min_val=-30.0,
        max_val=0.0,
        valid_mask=valid_mask,
        fill_invalid=0.0,
    )

    assert normalized[0, 0] == 0.0  # -30.0 -> 0.0
    assert normalized[0, 1] == 0.5  # -15.0 -> 0.5
    assert normalized[1, 0] == 1.0  # 0.0 -> 1.0
    assert normalized[1, 1] == 0.0  # Invalid pixel filled with 0.0
    assert np.all(normalized >= 0.0)
    assert np.all(normalized <= 1.0)


# ============================================================================
# SyntheticSARPreprocessor Pipeline Tests
# ============================================================================


def test_preprocessor_pipeline_strait_of_malacca():
    """Verify complete preprocessing pipeline on canonical Strait of Malacca scene."""
    scene_config = get_strait_of_malacca_scenario()
    raw_scene = SyntheticSARSceneGenerator.generate(scene_config)

    preprocessor = SyntheticSARPreprocessor()
    cfg = SARPreprocessorConfig(filter_type=SpeckleFilterType.LEE, window_size=5)
    result = preprocessor.preprocess(raw_scene, config=cfg)

    # 1. Result container types and properties
    assert isinstance(result, PreprocessedSARResult)
    assert result.shape == (512, 512)
    assert result.pixel_spacing == 10.0
    assert result.is_simulated is True
    assert result.ground_truth is not None
    assert len(result.ground_truth.vessel_targets) == 6

    # 2. Bands dtypes and shapes
    for band in [
        result.vv_filtered_linear,
        result.vh_filtered_linear,
        result.vv_db,
        result.vh_db,
        result.ratio_db,
        result.vv_normalized,
        result.vh_normalized,
        result.ratio_normalized,
    ]:
        assert band.shape == (512, 512)
        assert band.dtype == np.float32

    # 3. Mask
    assert result.valid_mask.shape == (512, 512)
    assert result.valid_mask.dtype == bool
    assert np.all(result.valid_mask)  # No land in Malacca open ocean scenario

    # 4. Normalized ML range strictly in [0.0, 1.0]
    for norm_band in [result.vv_normalized, result.vh_normalized, result.ratio_normalized]:
        assert np.all(norm_band >= 0.0)
        assert np.all(norm_band <= 1.0)
        assert not np.any(np.isnan(norm_band))

    # 5. Channel stack for PyTorch ML ingestion
    stack = result.get_channel_stack()
    assert stack.shape == (3, 512, 512)
    assert stack.dtype == np.float32
    assert np.all(stack >= 0.0)
    assert np.all(stack <= 1.0)


def test_preprocessor_pipeline_coastal_patrol_with_land_mask():
    """Verify preprocessing on Coastal Patrol scene with land masking."""
    scene_config = get_coastal_patrol_scenario()
    raw_scene = SyntheticSARSceneGenerator.generate(scene_config)

    preprocessor = SyntheticSARPreprocessor()
    cfg = SARPreprocessorConfig(apply_land_mask=True)
    result = preprocessor.preprocess(raw_scene, config=cfg)

    # Land mask should be reflected in valid_mask
    assert raw_scene.land_mask is not None
    assert np.any(raw_scene.land_mask)
    assert not np.all(result.valid_mask)

    # Land pixels in dB bands must be NaN
    land_coords = raw_scene.land_mask
    assert np.all(np.isnan(result.vv_db[land_coords]))
    assert np.all(np.isnan(result.vh_db[land_coords]))
    assert np.all(np.isnan(result.ratio_db[land_coords]))

    # But normalized arrays for ML ingestion must NOT have NaNs (land set to 0.0)
    assert not np.any(np.isnan(result.vv_normalized))
    assert np.all(result.vv_normalized[land_coords] == 0.0)


def test_preprocessor_pipeline_bypass_filtering():
    """Verify filter_type='none' leaves linear intensities unfiltered."""
    scene_config = SyntheticSceneConfig(dimensions=(64, 64), seed=42)
    raw_scene = SyntheticSARSceneGenerator.generate(scene_config)

    preprocessor = SyntheticSARPreprocessor()
    cfg = SARPreprocessorConfig(filter_type=SpeckleFilterType.NONE)
    result = preprocessor.preprocess(raw_scene, config=cfg)

    np.testing.assert_array_equal(result.vv_filtered_linear, raw_scene.vv_intensity)
    np.testing.assert_array_equal(result.vh_filtered_linear, raw_scene.vh_intensity)


def test_preprocessor_determinism():
    """Verify preprocessing the same raw scene yields bit-for-bit identical results."""
    scene_config = SyntheticSceneConfig(dimensions=(128, 128), seed=99)
    raw_scene = SyntheticSARSceneGenerator.generate(scene_config)

    preprocessor = SyntheticSARPreprocessor()
    res1 = preprocessor.preprocess(raw_scene)
    res2 = preprocessor.preprocess(raw_scene)

    np.testing.assert_array_equal(res1.vv_db, res2.vv_db)
    np.testing.assert_array_equal(res1.vh_db, res2.vh_db)
    np.testing.assert_array_equal(res1.ratio_db, res2.ratio_db)
    np.testing.assert_array_equal(res1.vv_normalized, res2.vv_normalized)
