"""Unit tests for the Ground-Truth Evaluation Engine & Benchmark Harness (Plan 03-03)."""

from datetime import datetime, timezone
import json
from pathlib import Path
import numpy as np
import pytest

from core.contracts.detection_contract import (
    DetectionEvaluationReport,
    OilSpillPolygon,
    SARSceneDetections,
    VesselDetection,
)
from core.contracts.sar_contract import SyntheticGroundTruth
from core.contracts.types import BoundingBox, GeoPoint
from core.detection.evaluator import DetectionEvaluator
from core.detection.pipeline import SARDetectorPipeline
from core.sar.ard import AnalysisReadySARScene


@pytest.fixture(scope="module")
def malacca_scene() -> AnalysisReadySARScene:
    """Load the canonical Strait of Malacca ARD scenario."""
    scene_path = Path("data/sample/sar/strait_of_malacca_spill")
    if not scene_path.exists():
        pytest.skip(f"Fixture not found at {scene_path}")
    return AnalysisReadySARScene.load(scene_path)


@pytest.fixture(scope="module")
def coastal_scene() -> AnalysisReadySARScene:
    """Load the canonical Coastal Patrol ARD scenario."""
    scene_path = Path("data/sample/sar/coastal_patrol")
    if not scene_path.exists():
        pytest.skip(f"Fixture not found at {scene_path}")
    return AnalysisReadySARScene.load(scene_path)


def test_evaluator_initialization():
    """Verify DetectionEvaluator initializes with configurable parameters."""
    evaluator = DetectionEvaluator(vessel_distance_cutoff_m=30.0)
    assert evaluator.vessel_distance_cutoff_m == 30.0

    default_evaluator = DetectionEvaluator()
    assert default_evaluator.vessel_distance_cutoff_m == 50.0


def test_malacca_benchmark_evaluation(malacca_scene: AnalysisReadySARScene):
    """Verify benchmark evaluation on canonical Strait of Malacca scenario.

    Acceptance Criteria:
    - Oil slick segmentation IoU >= 0.70 on confirmed crude slick.
    - Vessel detection F1-score >= 0.85 (targets: 6/6 matched).
    - Mean vessel localization error < 20 meters.
    - Formally validates synthetic provenance.
    """
    pipeline = SARDetectorPipeline()
    detections = pipeline.detect(malacca_scene)

    evaluator = DetectionEvaluator()
    report = evaluator.evaluate(malacca_scene, detections)

    assert isinstance(report, DetectionEvaluationReport)
    assert report.scene_id == malacca_scene.scene_id
    assert report.is_simulated_benchmark is True
    assert "SYNTHETIC BENCHMARK EVALUATION" in report.benchmark_disclaimer

    # Oil Slick Metrics
    sm = report.slick_metrics
    assert sm["iou_confirmed"] >= 0.70, f"IoU confirmed {sm['iou_confirmed']:.3f} < 0.70"
    assert sm["precision"] >= 0.70
    assert sm["recall"] >= 0.80
    assert sm["f1_score"] >= 0.75
    assert sm["area_error_pct"] < 30.0

    # Vessel Detection Metrics
    vm = report.vessel_metrics
    assert vm["true_positives"] == 6.0
    assert vm["false_positives"] == 0.0
    assert vm["false_negatives"] == 0.0
    assert vm["precision"] == 1.0
    assert vm["recall"] == 1.0
    assert vm["f1_score"] == 1.0
    assert vm["mean_localization_error_m"] < 20.0, f"Mean error {vm['mean_localization_error_m']}m >= 20m"
    assert vm["length_mae_m"] < 30.0

    # Executive Summary
    assert "EXCELLENT" in report.evaluation_summary


def test_coastal_patrol_benchmark_evaluation(coastal_scene: AnalysisReadySARScene):
    """Verify benchmark evaluation on Coastal Patrol scenario with coastal land mask."""
    pipeline = SARDetectorPipeline()
    detections = pipeline.detect(coastal_scene)

    evaluator = DetectionEvaluator()
    report = evaluator.evaluate(coastal_scene, detections)

    # Slick evaluation
    sm = report.slick_metrics
    assert sm["iou_confirmed"] >= 0.70, f"Coastal IoU {sm['iou_confirmed']:.3f} < 0.70"
    assert sm["total_detected_spills"] == 1.0

    # Vessel evaluation
    vm = report.vessel_metrics
    assert vm["true_positives"] == 4.0
    assert vm["false_positives"] == 0.0
    assert vm["false_negatives"] == 0.0
    assert vm["f1_score"] == 1.0
    assert vm["mean_localization_error_m"] < 20.0


def test_evaluator_math_edge_cases():
    """Verify mathematical robustness under synthetic corner cases: perfect, empty, and mismatched."""
    evaluator = DetectionEvaluator(vessel_distance_cutoff_m=50.0)

    # 1. Clean sea scenario: 0 ground truth, 0 detections -> perfect score
    empty_scene = AnalysisReadySARScene(
        scene_id="EMPTY_SCENE",
        acquisition_time=datetime.now(timezone.utc),
        crs="EPSG:4326",
        bbox=BoundingBox(min_lat=0.0, min_lon=0.0, max_lat=0.1, max_lon=0.1),
        shape=(100, 100),
        pixel_spacing=10.0,
        bands={"VV_dB": np.zeros((100, 100)), "VH_dB": np.zeros((100, 100))},
        ground_truth=SyntheticGroundTruth(scene_id="EMPTY_SCENE", vessel_targets=[], oil_slicks=[]),
    )
    empty_detections = SARSceneDetections(
        scene_id="EMPTY_SCENE",
        detection_time=datetime.now(timezone.utc),
        vessels=[],
        oil_spills=[],
    )

    empty_report = evaluator.evaluate(empty_scene, empty_detections)
    assert empty_report.vessel_metrics["precision"] == 1.0
    assert empty_report.vessel_metrics["recall"] == 1.0
    assert empty_report.vessel_metrics["f1_score"] == 1.0
    assert empty_report.slick_metrics["iou_confirmed"] == 1.0

    # 2. False alarm scenario: 0 ground truth vessels, 1 false alarm detected
    fa_detections = SARSceneDetections(
        scene_id="EMPTY_SCENE",
        detection_time=datetime.now(timezone.utc),
        vessels=[
            VesselDetection(
                detection_id="FA_001",
                confidence=0.85,
                bbox=(10, 10, 20, 20),
                location=GeoPoint(lat=0.05, lon=0.05),
            )
        ],
        oil_spills=[],
    )
    fa_report = evaluator.evaluate(empty_scene, fa_detections)
    assert fa_report.vessel_metrics["true_positives"] == 0.0
    assert fa_report.vessel_metrics["false_positives"] == 1.0
    assert fa_report.vessel_metrics["precision"] == 0.0
    assert fa_report.vessel_metrics["f1_score"] == 0.0

    # 3. Distance cutoff exceeding threshold: target at 100m with cutoff at 50m
    gt_scene = AnalysisReadySARScene(
        scene_id="GT_SCENE",
        acquisition_time=datetime.now(timezone.utc),
        crs="EPSG:4326",
        bbox=BoundingBox(min_lat=0.0, min_lon=0.0, max_lat=0.1, max_lon=0.1),
        shape=(100, 100),
        pixel_spacing=10.0,
        bands={"VV_dB": np.zeros((100, 100)), "VH_dB": np.zeros((100, 100))},
        ground_truth=SyntheticGroundTruth(
            scene_id="GT_SCENE",
            vessel_targets=[
                {
                    "target_id": "V_GT",
                    "center_lat": 1.0000,
                    "center_lon": 100.0000,
                    "center_pixel": [50, 50],
                    "length_m": 100.0,
                }
            ],
            oil_slicks=[],
        ),
    )
    # Put detection ~200m away (lat offset 0.002 deg ~ 222 meters)
    offset_det = SARSceneDetections(
        scene_id="GT_SCENE",
        detection_time=datetime.now(timezone.utc),
        vessels=[
            VesselDetection(
                detection_id="V_DET",
                confidence=0.90,
                bbox=(48, 48, 52, 52),
                location=GeoPoint(lat=1.0020, lon=100.0000),  # > 200m away
            )
        ],
        oil_spills=[],
    )
    cutoff_report = evaluator.evaluate(gt_scene, offset_det)
    assert cutoff_report.vessel_metrics["true_positives"] == 0.0
    assert cutoff_report.vessel_metrics["false_positives"] == 1.0
    assert cutoff_report.vessel_metrics["false_negatives"] == 1.0


def test_report_persistence_and_deserialization(malacca_scene: AnalysisReadySARScene, tmp_path: Path):
    """Verify evaluation report JSON persistence and deserialization."""
    pipeline = SARDetectorPipeline()
    detections = pipeline.detect(malacca_scene)
    evaluator = DetectionEvaluator()
    report = evaluator.evaluate(malacca_scene, detections)

    report_path = report.save_report(tmp_path / "evaluation_report.json")
    assert report_path.exists()

    loaded = DetectionEvaluationReport.load_report(report_path)
    assert loaded.scene_id == report.scene_id
    assert loaded.vessel_metrics == report.vessel_metrics
    assert loaded.slick_metrics == report.slick_metrics
    assert loaded.is_simulated_benchmark is True


def test_strict_ground_truth_isolation(malacca_scene: AnalysisReadySARScene):
    """Verify evaluation never modifies input detections or their confidence scores."""
    pipeline = SARDetectorPipeline()
    detections = pipeline.detect(malacca_scene)

    vessel_confidences_before = [v.confidence for v in detections.vessels]
    spill_confidences_before = [s.confidence for s in detections.oil_spills]

    evaluator = DetectionEvaluator()
    _ = evaluator.evaluate(malacca_scene, detections)

    vessel_confidences_after = [v.confidence for v in detections.vessels]
    spill_confidences_after = [s.confidence for s in detections.oil_spills]

    assert vessel_confidences_before == vessel_confidences_after
    assert spill_confidences_before == spill_confidences_after
    assert detections.is_simulated_ground_truth is False
