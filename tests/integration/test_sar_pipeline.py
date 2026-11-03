"""End-to-End SAR Pipeline Integration Test (Plan 02-04).

Verifies the complete lifecycle of synthetic Sentinel-1 SAR products:
Synthetic Generation -> Adaptive Preprocessing -> ARD Packaging ->
Serialization (NPZ + JSON + Preview PNG) -> Deserialization & Integrity Verification.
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
from core.sar.synthetic.generator import SyntheticSARSceneGenerator
from core.sar.synthetic.scenarios import materialize_canonical_scenarios


def test_sar_pipeline_e2e(tmp_path: Path):
    """Verify complete end-to-end SAR pipeline flow without intermediate file leaks."""
    out_dir = tmp_path / "sar_pipeline_run"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Configure a multi-feature synthetic SAR surveillance scene
    config = SyntheticSceneConfig(
        scene_id="SYNTHETIC_S1_IW_E2E_VERIFICATION",
        dimensions=(256, 256),
        pixel_spacing=10.0,
        center_lat=12.95,
        center_lon=80.35,
        sea_state="moderate",
        vessels=[
            VesselFeatureConfig(
                row=80, col=90, length_m=120.0, beam_m=20.0, heading_deg=45.0, rcs_multiplier=25.0
            ),
            VesselFeatureConfig(
                row=180, col=160, length_m=45.0, beam_m=9.0, heading_deg=210.0, rcs_multiplier=15.0
            ),
        ],
        slicks=[
            OilSlickFeatureConfig(
                row=120,
                col=140,
                major_axis_px=24,
                minor_axis_px=12,
                rotation_deg=30.0,
                damping_ratio_db=9.0,
                is_look_alike=False,
            )
        ],
        has_land=True,
        seed=777,
    )

    # 2. Run synthetic SAR scene generator
    raw_scene = SyntheticSARSceneGenerator.generate(config)
    assert raw_scene.shape == (256, 256)
    assert raw_scene.metadata.is_simulated is True
    assert raw_scene.land_mask is not None

    # 3. Execute radar preprocessing pipeline (Lee filter, calibration, ratio, masking, normalization)
    preprocessor = SyntheticSARPreprocessor()
    prep_result = preprocessor.process(raw_scene)
    assert prep_result.shape == (256, 256)
    assert prep_result.valid_mask is not None

    # 4. Package into AnalysisReadySARScene (ARD)
    ard_scene = AnalysisReadySARScene.from_preprocessed(prep_result)
    assert ard_scene.scene_id == config.scene_id
    assert ard_scene.is_simulated is True

    # 5. Serialize products to disk
    ard_scene.save(out_dir)

    # 6. Render and persist false-color 8-bit preview PNG
    preview_file = out_dir / "preview.png"
    SARPreviewGenerator.save_preview_png(ard_scene, preview_file)

    # 7. Verification of persisted product artifacts
    npz_file = out_dir / "bands.npz"
    metadata_file = out_dir / "metadata.json"
    gt_file = out_dir / "ground_truth.json"

    assert npz_file.is_file() and npz_file.stat().st_size > 0
    assert metadata_file.is_file() and metadata_file.stat().st_size > 0
    assert gt_file.is_file() and gt_file.stat().st_size > 0
    assert preview_file.is_file() and preview_file.stat().st_size > 0

    # 8. Deserialization and numerical round-trip verification
    reloaded_scene = AnalysisReadySARScene.load(out_dir)
    assert reloaded_scene.scene_id == config.scene_id
    assert reloaded_scene.shape == (256, 256)
    assert reloaded_scene.pixel_spacing == 10.0
    assert reloaded_scene.is_simulated is True
    assert reloaded_scene.ground_truth is not None

    # Verify ground truth targets
    assert len(reloaded_scene.ground_truth.vessel_targets) == 2
    assert len(reloaded_scene.ground_truth.oil_slicks) == 1
    assert reloaded_scene.ground_truth.has_land is True

    # Verify no unmasked NaNs or Infs exist in normalized arrays
    for norm_band_name in ["VV_normalized", "VH_normalized", "ratio_normalized"]:
        norm_arr = reloaded_scene.bands[norm_band_name]
        assert not np.any(np.isnan(norm_arr)), f"NaN detected in {norm_band_name}"
        assert not np.any(np.isinf(norm_arr)), f"Inf detected in {norm_band_name}"
        assert np.all(norm_arr >= 0.0)
        assert np.all(norm_arr <= 1.0)

    # Verify tensor export readiness
    tensor = reloaded_scene.to_tensor_array(normalized=True)
    assert tensor.shape == (3, 256, 256)
    assert tensor.dtype == np.float32
    assert tensor.flags.c_contiguous

    # Verify preview image properties and metadata
    with Image.open(preview_file) as img:
        assert img.format == "PNG"
        assert img.size == (256, 256)
        assert img.info.get("is_simulated") == "True"
        assert "SYNTHETIC" in img.info.get("Notice", "")


def test_sar_pipeline_materialize_canonical_scenarios(tmp_path: Path):
    """Verify materialize_canonical_scenarios correctly builds both golden fixtures."""
    out_dir = tmp_path / "canonical_fixtures"
    results = materialize_canonical_scenarios(output_base_dir=out_dir)

    assert "strait_of_malacca_spill" in results
    assert "coastal_patrol" in results

    for scenario_name, path in results.items():
        assert path.is_dir()
        assert (path / "bands.npz").is_file()
        assert (path / "metadata.json").is_file()
        assert (path / "ground_truth.json").is_file()
        assert (path / "preview.png").is_file()

        # Load back ARD scene to confirm integrity
        scene = AnalysisReadySARScene.load(path)
        assert scene.is_simulated is True
        assert scene.shape == (512, 512)
        assert scene.ground_truth is not None
        assert len(scene.ground_truth.vessel_targets) > 0
        assert len(scene.ground_truth.oil_slicks) > 0
