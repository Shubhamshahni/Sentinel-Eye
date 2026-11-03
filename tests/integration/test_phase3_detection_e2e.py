"""End-to-End Integration Tests for Phase 3 Detection Engine (Plan 03-03).

Executes the full SARDetectorPipeline, DetectionOverlayGenerator, and DetectionEvaluator
across both canonical Sentinel-1 SAR scenarios:
1. Canonical Scenario 1: Strait of Malacca (Heavy shipping strait with crude oil discharge & look-alike).
2. Canonical Scenario 2: Coastal Patrol (Nearshore patrol with coastal land boundary & diesel spill).

Verifies:
- End-to-end pipeline execution and latency (< 1.0s CPU).
- Visual overlay PNG generation with high-visibility contours and bounding boxes.
- Objective quantitative benchmark metrics against synthetic ground truth:
  - Oil spill segmentation IoU >= 0.70.
  - Vessel detection F1-score >= 0.85.
  - Vessel centroid localization error < 20 meters.
- Complete land suppression (0 false alarms on land).
- Phase 4 export contracts (`detections.json`, `vessels.geojson`, `spills.geojson`).
- Materialization of visual and detection outputs in data/processed/.
"""

import json
from pathlib import Path
import numpy as np
from PIL import Image
import pytest

from core.contracts.detection_contract import (
    DetectionEvaluationReport,
    SARSceneDetections,
    VesselDetection,
)
from core.detection.evaluator import DetectionEvaluator
from core.detection.pipeline import SARDetectorPipeline
from core.sar.ard import AnalysisReadySARScene


@pytest.fixture(scope="module")
def processed_output_dir() -> Path:
    """Return and ensure destination for materialized detection outputs."""
    out_dir = Path("data/processed/detections")
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def test_malacca_spill_e2e_pipeline(processed_output_dir: Path):
    """Scenario 1: Strait of Malacca End-to-End Detection, Overlay, and Evaluation.

    Acceptance Criteria:
    - 6/6 vessels detected (F1 = 1.00, localization error < 20m).
    - 2/2 slicks detected (1 confirmed crude spill, 1 look-alike suspect).
    - Confirmed slick segmentation IoU >= 0.70.
    - Detection latency < 1.0s.
    - Persists valid overlay PNG and Phase 4 GeoJSON/JSON manifests.
    """
    scene_path = Path("data/sample/sar/strait_of_malacca_spill")
    if not scene_path.exists():
        pytest.skip(f"Scenario 1 fixture not found at {scene_path}")

    # 1. Load AnalysisReadySARScene
    scene = AnalysisReadySARScene.load(scene_path)
    assert scene.scene_id == "SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA"

    # 2. Run Pipeline Orchestration & Artifact Materialization
    scenario_out_dir = processed_output_dir / "strait_of_malacca_spill"
    pipeline = SARDetectorPipeline(proximity_threshold_km=5.0)

    detections, overlay_path = pipeline.process_and_save(
        scene=scene,
        output_dir=scenario_out_dir,
        save_overlay=True,
    )

    # Validate Pipeline Outputs
    assert isinstance(detections, SARSceneDetections)
    assert detections.total_vessels == 6
    assert detections.total_spills == 2
    assert detections.execution_time_ms < 1000.0, f"Execution latency too high: {detections.execution_time_ms} ms"
    assert detections.is_simulated_ground_truth is False

    # Validate Visual Overlay
    assert overlay_path is not None
    assert overlay_path.exists()
    with Image.open(overlay_path) as img:
        assert img.size == (512, 512)
        assert img.mode == "RGB"
        assert img.info.get("TotalVessels") == "6"

    # Validate Phase 4 Export Files
    det_json = scenario_out_dir / "detections.json"
    vessels_geojson = scenario_out_dir / "vessels.geojson"
    spills_geojson = scenario_out_dir / "spills.geojson"
    all_geojson = scenario_out_dir / "all_detections.geojson"

    assert det_json.exists()
    assert vessels_geojson.exists()
    assert spills_geojson.exists()
    assert all_geojson.exists()

    with open(vessels_geojson, "r", encoding="utf-8") as f:
        v_data = json.load(f)
        assert len(v_data["features"]) == 6

    with open(spills_geojson, "r", encoding="utf-8") as f:
        s_data = json.load(f)
        assert len(s_data["features"]) == 2

    # 3. Ground-Truth Quantitative Benchmark Evaluation
    evaluator = DetectionEvaluator()
    report = evaluator.evaluate(scene, detections)
    report_file = report.save_report(scenario_out_dir / "evaluation_report.json")
    assert report_file.exists()

    # Benchmark Assertions
    slick_m = report.slick_metrics
    assert slick_m["iou_confirmed"] >= 0.70, f"Confirmed IoU {slick_m['iou_confirmed']} < 0.70"
    assert slick_m["area_error_pct"] < 30.0

    vessel_m = report.vessel_metrics
    assert vessel_m["f1_score"] >= 0.85, f"Vessel F1 {vessel_m['f1_score']} < 0.85"
    assert vessel_m["mean_localization_error_m"] < 20.0, f"Loc error {vessel_m['mean_localization_error_m']}m >= 20m"
    assert vessel_m["true_positives"] == 6.0
    assert vessel_m["false_positives"] == 0.0
    assert vessel_m["false_negatives"] == 0.0

    # Phase 4 Candidate Export Helper Verification
    cand_records = detections.to_vessel_candidate_records()
    assert len(cand_records) == 6
    for cand in cand_records:
        assert isinstance(cand, VesselDetection)
        assert cand.location.lat is not None
        assert cand.location.lon is not None
        assert cand.detection_time == scene.acquisition_time


def test_coastal_patrol_e2e_pipeline(processed_output_dir: Path):
    """Scenario 2: Coastal Patrol End-to-End Detection, Overlay, and Evaluation.

    Acceptance Criteria:
    - 4/4 patrol vessels detected (F1 = 1.00).
    - 1 nearshore diesel spill detected.
    - Zero false alarms on terrestrial land.
    - Confirmed slick segmentation IoU >= 0.70.
    - Persists valid overlay PNG and Phase 4 GeoJSON/JSON manifests.
    """
    scene_path = Path("data/sample/sar/coastal_patrol")
    if not scene_path.exists():
        pytest.skip(f"Scenario 2 fixture not found at {scene_path}")

    # 1. Load AnalysisReadySARScene
    scene = AnalysisReadySARScene.load(scene_path)
    assert scene.scene_id == "SYNTHETIC_S1_IW_GRDH_COASTAL_PATROL"

    # 2. Run Pipeline Orchestration & Artifact Materialization
    scenario_out_dir = processed_output_dir / "coastal_patrol"
    pipeline = SARDetectorPipeline(proximity_threshold_km=5.0)

    detections, overlay_path = pipeline.process_and_save(
        scene=scene,
        output_dir=scenario_out_dir,
        save_overlay=True,
    )

    # Validate Pipeline Outputs
    assert isinstance(detections, SARSceneDetections)
    assert detections.total_vessels == 4
    assert detections.total_spills == 1
    assert detections.execution_time_ms < 1000.0
    assert detections.is_simulated_ground_truth is False

    # Land Suppression Verification: all detections must be within valid ocean mask
    valid_mask = scene.bands["valid_mask"]
    for v in detections.vessels:
        r, c = scene.geo_to_pixel(v.location.lat, v.location.lon, clamp=True)
        assert valid_mask[r, c] is True or valid_mask[r, c] == 1, (
            f"Vessel {v.detection_id} detected on terrestrial land at row {r}, col {c}!"
        )

    # Validate Visual Overlay
    assert overlay_path is not None
    assert overlay_path.exists()
    with Image.open(overlay_path) as img:
        assert img.size == (512, 512)
        assert img.mode == "RGB"
        assert img.info.get("TotalVessels") == "4"

    # 3. Ground-Truth Quantitative Benchmark Evaluation
    evaluator = DetectionEvaluator()
    report = evaluator.evaluate(scene, detections)
    report_file = report.save_report(scenario_out_dir / "evaluation_report.json")
    assert report_file.exists()

    # Benchmark Assertions
    slick_m = report.slick_metrics
    assert slick_m["iou_confirmed"] >= 0.70, f"Coastal IoU {slick_m['iou_confirmed']} < 0.70"

    vessel_m = report.vessel_metrics
    assert vessel_m["f1_score"] >= 0.85
    assert vessel_m["mean_localization_error_m"] < 20.0
    assert vessel_m["true_positives"] == 4.0
    assert vessel_m["false_positives"] == 0.0
    assert vessel_m["false_negatives"] == 0.0
