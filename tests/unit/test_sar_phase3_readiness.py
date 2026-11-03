"""Unit tests for Phase 3 Readiness Verification & Interoperability (Plan 02-04).

Validates:
1. ARD band data can be converted into standard (C, H, W) PyTorch-ready tensor arrays.
2. Ground-truth bounding boxes align with high-RCS vessel targets in rasters.
3. Ground-truth oil slick masks align with low-backscatter attenuated regions.
4. Patch extraction delivers correctly shaped (C, patch_size, patch_size) chips for inference.
5. Canonical materialized scenario fixtures exist, load cleanly, and carry simulation metadata.
"""

import json
from pathlib import Path
import numpy as np
import pytest
from PIL import Image

from core.contracts.sar_contract import (
    OilSlickFeatureConfig,
    SyntheticSceneConfig,
    VesselFeatureConfig,
)
from core.sar.ard import AnalysisReadySARScene
from core.sar.preprocessing.pipeline import SyntheticSARPreprocessor
from core.sar.preview import SARPreviewGenerator
from core.sar.synthetic.features import create_slick_mask
from core.sar.synthetic.generator import SyntheticSARSceneGenerator
from core.sar.synthetic.scenarios import (
    get_coastal_patrol_scenario,
    get_strait_of_malacca_scenario,
)


@pytest.fixture(scope="module")
def strait_of_malacca_ard() -> AnalysisReadySARScene:
    """Fixture returning the canonical Strait of Malacca ARD scene."""
    fixture_dir = Path("data/sample/sar/strait_of_malacca_spill")
    if fixture_dir.exists() and (fixture_dir / "bands.npz").exists():
        return AnalysisReadySARScene.load(fixture_dir)

    # Fallback to in-memory generation if not yet materialized
    cfg = get_strait_of_malacca_scenario()
    raw = SyntheticSARSceneGenerator.generate(cfg)
    prep = SyntheticSARPreprocessor().process(raw)
    return AnalysisReadySARScene.from_preprocessed(prep)


@pytest.fixture(scope="module")
def coastal_patrol_ard() -> AnalysisReadySARScene:
    """Fixture returning the canonical Coastal Patrol ARD scene."""
    fixture_dir = Path("data/sample/sar/coastal_patrol")
    if fixture_dir.exists() and (fixture_dir / "bands.npz").exists():
        return AnalysisReadySARScene.load(fixture_dir)

    # Fallback to in-memory generation if not yet materialized
    cfg = get_coastal_patrol_scenario()
    raw = SyntheticSARSceneGenerator.generate(cfg)
    prep = SyntheticSARPreprocessor().process(raw)
    return AnalysisReadySARScene.from_preprocessed(prep)


# ============================================================================
# Task 2: Phase 3 Consumption Readiness Tests
# ============================================================================


def test_ard_to_pytorch_tensor_compatibility(strait_of_malacca_ard: AnalysisReadySARScene):
    """Verify bands can be formatted into standard (C, H, W) PyTorch-ready float32 tensors."""
    ard = strait_of_malacca_ard
    h, w = ard.shape

    # 1. Test via direct bands access (as Phase 3 DataLoader would do)
    vv_norm = ard.bands["VV_normalized"]
    vh_norm = ard.bands["VH_normalized"]
    ratio_norm = ard.bands["ratio_normalized"]

    tensor_stack = np.stack([vv_norm, vh_norm, ratio_norm], axis=0)

    # Shape must be (C=3, H=512, W=512)
    assert tensor_stack.shape == (3, h, w)
    # Data type must be float32 for deep learning model ingestion
    assert tensor_stack.dtype == np.float32
    # All values must strictly reside in [0.0, 1.0]
    assert np.all(tensor_stack >= 0.0)
    assert np.all(tensor_stack <= 1.0)
    # Zero NaNs or Infs allowed in ML tensor
    assert not np.any(np.isnan(tensor_stack))
    assert not np.any(np.isinf(tensor_stack))
    # Memory must be C-contiguous for zero-copy tensor wrapping
    assert tensor_stack.flags.c_contiguous

    # 2. Test via ARD helper method
    helper_tensor = ard.to_tensor_array(normalized=True)
    assert helper_tensor.shape == (3, h, w)
    assert helper_tensor.dtype == np.float32
    np.testing.assert_array_equal(tensor_stack, helper_tensor)

    # 3. Test alias bands VV_dB_norm, VH_dB_norm, ratio_dB_norm
    assert "VV_dB_norm" in ard.bands
    assert "VH_dB_norm" in ard.bands
    assert "ratio_dB_norm" in ard.bands
    np.testing.assert_array_equal(ard.bands["VV_dB_norm"], vv_norm)
    np.testing.assert_array_equal(ard.bands["VH_dB_norm"], vh_norm)
    np.testing.assert_array_equal(ard.bands["ratio_dB_norm"], ratio_norm)


def test_ground_truth_label_alignment(strait_of_malacca_ard: AnalysisReadySARScene):
    """Verify bounding boxes encompass high-RCS vessel targets and slick masks cover dark spots."""
    ard = strait_of_malacca_ard
    gt = ard.ground_truth
    assert gt is not None

    vv_db = ard.bands["VV_dB"]
    vh_db = ard.bands["VH_dB"]
    mean_clutter_vv = float(np.mean(vv_db))

    # 1. Verify Vessel Targets Alignment
    assert len(gt.vessel_targets) == 6
    for vessel in gt.vessel_targets:
        min_r, min_c, max_r, max_c = vessel["pixel_bbox"]
        cr, cc = vessel["center_pixel"]

        # Center must be inside the bounding box
        assert min_r <= cr <= max_r
        assert min_c <= cc <= max_c

        # Bounding box patch
        crop_vv = vv_db[min_r : max_r + 1, min_c : max_c + 1]
        crop_vh = vh_db[min_r : max_r + 1, min_c : max_c + 1]

        # The peak vessel backscatter inside the box must be significantly above sea clutter
        peak_vv = float(np.max(crop_vv))
        peak_vh = float(np.max(crop_vh))
        assert peak_vv > mean_clutter_vv + 6.0  # At least 6 dB above clutter mean
        assert peak_vh > -15.0  # Strong depolarizing cross-pol return

        # Geographic coordinates must be valid
        assert 1.0 <= vessel["center_lat"] <= 1.5
        assert 103.5 <= vessel["center_lon"] <= 104.0

    # 2. Verify Oil Slick Alignment
    assert len(gt.oil_slicks) == 2
    for slick in gt.oil_slicks:
        min_r, min_c, max_r, max_c = slick["pixel_bbox"]
        cr, cc = slick["center_pixel"]

        assert min_r <= cr <= max_r
        assert min_c <= cc <= max_c

        # Generate binary mask using helper
        mask = create_slick_mask(slick, ard.shape)
        assert np.any(mask)

        # Average backscatter inside slick core must be significantly attenuated below clutter
        slick_vv_mean = float(np.mean(vv_db[mask]))
        assert slick_vv_mean < mean_clutter_vv - 4.0

        # Boundary polygon vertices check
        assert "polygon_pixels" in slick
        assert len(slick["polygon_pixels"]) >= 16
        for pr, pc in slick["polygon_pixels"]:
            assert 0 <= pr < ard.height
            assert 0 <= pc < ard.width

        # Geographic polygon check
        assert "polygon_geo" in slick
        assert len(slick["polygon_geo"]) == len(slick["polygon_pixels"])
        for lat, lon in slick["polygon_geo"]:
            assert 1.0 <= lat <= 1.5
            assert 103.5 <= lon <= 104.0


def test_patch_extraction_for_inference(strait_of_malacca_ard: AnalysisReadySARScene):
    """Verify localized patch extraction creates multi-channel chips suitable for ML detectors."""
    ard = strait_of_malacca_ard

    # Target 1: Extract 256x256 patch centered on first vessel
    first_vessel = ard.ground_truth.vessel_targets[0]
    vr, vc = first_vessel["center_pixel"]

    patch_normalized = ard.extract_patch(
        center_row=vr,
        center_col=vc,
        patch_size=256,
        channels=["VV_normalized", "VH_normalized", "ratio_normalized"],
    )

    assert patch_normalized.shape == (3, 256, 256)
    assert patch_normalized.dtype == np.float32
    assert np.all(patch_normalized >= 0.0)
    assert np.all(patch_normalized <= 1.0)
    assert not np.any(np.isnan(patch_normalized))

    # Target 2: Edge patch extraction (near top-left corner, triggering boundary padding)
    edge_patch = ard.extract_patch(
        center_row=20,
        center_col=20,
        patch_size=256,
        channels=["VV_dB", "VH_dB"],
        pad_mode="constant",
        pad_value=-30.0,
    )

    assert edge_patch.shape == (2, 256, 256)
    assert edge_patch.dtype == np.float32
    # Padded exterior should have constant fill value
    assert edge_patch[0, 0, 0] == -30.0


# ============================================================================
# Canonical Scenario Fixture Persistence & Simulation Metadata Tests
# ============================================================================


@pytest.mark.parametrize(
    "scenario_name,expected_vessels,expected_slicks,has_land",
    [
        ("strait_of_malacca_spill", 6, 2, False),
        ("coastal_patrol", 4, 1, True),
    ],
)
def test_materialized_canonical_fixtures_completeness(
    scenario_name: str,
    expected_vessels: int,
    expected_slicks: int,
    has_land: bool,
):
    """Verify canonical scenario fixtures on disk contain all four required files and valid metadata."""
    base_dir = Path("data/sample/sar") / scenario_name
    assert base_dir.exists(), f"Missing canonical fixture directory: {base_dir}"

    npz_path = base_dir / "bands.npz"
    metadata_path = base_dir / "metadata.json"
    gt_path = base_dir / "ground_truth.json"
    preview_path = base_dir / "preview.png"

    # All 4 files must exist and be non-empty
    for p in [npz_path, metadata_path, gt_path, preview_path]:
        assert p.is_file(), f"File {p} does not exist"
        assert p.stat().st_size > 0, f"File {p} is empty"

    # 1. Verify metadata.json
    with open(metadata_path, "r", encoding="utf-8") as f:
        meta_dict = json.load(f)

    assert meta_dict["is_simulated"] is True
    assert "SYNTHETIC" in meta_dict["simulation_disclaimer"]
    assert meta_dict["shape"] == [512, 512]
    assert meta_dict["pixel_spacing"] == 10.0
    assert "VV_dB" in meta_dict["band_names"]
    assert "VV_normalized" in meta_dict["band_names"]

    # 2. Verify ground_truth.json
    with open(gt_path, "r", encoding="utf-8") as f:
        gt_dict = json.load(f)

    assert gt_dict["is_simulated"] is True
    assert "SYNTHETIC" in gt_dict["simulation_disclaimer"]
    assert gt_dict["has_land"] is has_land
    assert len(gt_dict["vessel_targets"]) == expected_vessels
    assert len(gt_dict["oil_slicks"]) == expected_slicks

    # 3. Verify bands.npz
    with np.load(npz_path) as npz:
        assert "VV_dB" in npz
        assert "VH_dB" in npz
        assert "ratio_dB" in npz
        assert "valid_mask" in npz
        assert "VV_normalized" in npz
        assert npz["VV_dB"].shape == (512, 512)
        assert npz["valid_mask"].dtype == bool

    # 4. Verify preview.png and embedded metadata
    with Image.open(preview_path) as img:
        assert img.format == "PNG"
        assert img.size == (512, 512)
        assert img.mode == "RGB"
        # Check embedded text chunks
        info = img.info
        assert info.get("is_simulated") == "True"
        assert "SYNTHETIC RADAR DATA" in info.get("Notice", "")

    # 5. Verify ARD loader reconstitutes the complete scene
    reconstituted = AnalysisReadySARScene.load(base_dir)
    assert reconstituted.scene_id == meta_dict["scene_id"]
    assert reconstituted.is_simulated is True
    assert reconstituted.ground_truth is not None
    assert len(reconstituted.ground_truth.vessel_targets) == expected_vessels
