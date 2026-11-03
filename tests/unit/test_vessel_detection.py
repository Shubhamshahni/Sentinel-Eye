"""Unit tests for the SAR Vessel Target Detection & Characterization Engine (Plan 03-02)."""

from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pytest
from scipy import ndimage

from core.contracts.detection_contract import (
    VesselDetection,
    VesselDetectionResult,
)
from core.contracts.sar_contract import (
    SyntheticSceneConfig,
    VesselFeatureConfig,
)
from core.contracts.types import BoundingBox, GeoPoint
from core.detection.vessel import VesselDetector
from core.sar.ard import AnalysisReadySARScene
from core.sar.preprocessing.pipeline import SyntheticSARPreprocessor
from core.sar.synthetic.generator import SyntheticSARSceneGenerator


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


@pytest.fixture(scope="module")
def clean_ocean_scene() -> AnalysisReadySARScene:
    """Generate a clean synthetic SAR scene containing sea clutter and land, but zero vessels."""
    cfg = SyntheticSceneConfig(
        scene_id="SYNTHETIC_CLEAN_OCEAN_SCENE",
        dimensions=(512, 512),
        pixel_spacing=10.0,
        center_lat=1.25,
        center_lon=103.85,
        sea_state="moderate",
        vessels=[],
        slicks=[],
        has_land=True,
        seed=777,
    )
    raw = SyntheticSARSceneGenerator.generate(cfg)
    prep = SyntheticSARPreprocessor().process(raw)
    return AnalysisReadySARScene.from_preprocessed(prep)


def test_clutter_stats_estimation_robustness():
    """Verify sea clutter baseline calculation ignores masked land and extreme outliers."""
    h, w = 100, 100
    vv = np.full((h, w), -14.0, dtype=np.float32)
    vh = np.full((h, w), -23.0, dtype=np.float32)
    valid_mask = np.ones((h, w), dtype=bool)

    # Inject land with high values in top 20 rows
    vv[:20, :] = 5.0
    vh[:20, :] = 0.0
    valid_mask[:20, :] = False  # land masked

    # Inject a few high-backscatter metallic vessel hotspots in ocean
    vv[40:43, 40:43] = 4.0
    vh[40:43, 40:43] = 0.0

    # Inject a dark oil slick patch in ocean
    vv[70:80, 70:80] = -24.0
    vh[70:80, 70:80] = -30.0

    stats = VesselDetector.estimate_clutter_stats(vv, vh, valid_mask)
    assert stats["ocean_pixel_count"] == 8000.0
    # Trimmed percentiles should reject land (masked), dark spot (low 10%), and vessels (high 10%)
    assert pytest.approx(stats["clutter_mean_vh"], abs=0.5) == -23.0
    assert pytest.approx(stats["clutter_mean_vv"], abs=0.5) == -14.0


def test_strait_of_malacca_vessel_detection(malacca_scene: AnalysisReadySARScene):
    """Verify end-to-end detection on canonical Strait of Malacca scenario (6 vessels).

    Acceptance criteria:
    - Exactly 6 vessels detected.
    - Recall = 100%, Precision = 100%, F1 = 1.0.
    - Centroid localization error < 20 meters (< 2.0 pixels) for each target.
    - Dimension extraction correlates with ground-truth vessel size.
    """
    detector = VesselDetector()
    result = detector.detect(malacca_scene)

    assert isinstance(result, VesselDetectionResult)
    assert result.scene_id == malacca_scene.scene_id
    assert result.is_simulated_ground_truth is False
    assert result.total_vessels_detected == 6
    assert len(result.vessels) == 6

    # Compare with ground truth (for test verification only!)
    gt_vessels = malacca_scene.ground_truth.vessel_targets
    assert len(gt_vessels) == 6

    matched_gt_ids = set()
    for det in result.vessels:
        assert det.center_pixel is not None
        dr, dc = det.center_pixel
        # Find nearest ground truth
        best_gt = None
        min_dist = 999999.0
        for gt in gt_vessels:
            gr, gc = gt["center_pixel"]
            dist_px = np.sqrt((dr - gr) ** 2 + (dc - gc) ** 2)
            if dist_px < min_dist:
                min_dist = dist_px
                best_gt = gt

        assert best_gt is not None
        matched_gt_ids.add(best_gt["target_id"])

        # Localization error must be < 2.0 pixels (< 20 meters at 10m/pixel)
        dist_m = min_dist * malacca_scene.pixel_spacing
        assert dist_m < 20.0, f"Vessel {best_gt['target_id']} localization error {dist_m:.2f}m >= 20m"

        # Check physical estimates
        assert det.estimated_length_m is not None and det.estimated_length_m > 0.0
        assert det.estimated_width_m is not None and det.estimated_width_m > 0.0

        # Confidence bounds and explainability
        assert 0.0 <= det.confidence <= 1.0
        assert len(det.explainability_flags) >= 2
        assert det.rcs_contrast_db is not None and det.rcs_contrast_db > 10.0
        assert det.is_simulated_ground_truth is False
        assert det.detection_time == malacca_scene.acquisition_time

    assert len(matched_gt_ids) == 6, "Every ground-truth vessel must be matched exactly once"


def test_coastal_patrol_vessel_detection_and_land_rejection(coastal_scene: AnalysisReadySARScene):
    """Verify end-to-end detection on Coastal Patrol scenario with land boundary.

    Acceptance criteria:
    - Exactly 4 vessels detected.
    - Zero false alarms on land.
    - Recall = 100%, Precision = 100%, F1 = 1.0.
    - All detected centroids fall strictly within valid ocean domain.
    """
    detector = VesselDetector()
    result = detector.detect(coastal_scene)

    assert result.total_vessels_detected == 4
    assert len(result.vessels) == 4

    # Verify zero detections on land
    valid_mask = coastal_scene.bands["valid_mask"]
    for det in result.vessels:
        assert det.center_pixel is not None
        cr, cc = int(round(det.center_pixel[0])), int(round(det.center_pixel[1]))
        assert bool(valid_mask[cr, cc]) is True, f"Detection {det.detection_id} located on masked land at ({cr}, {cc})"

    # Verify match with the 4 ground-truth vessels
    gt_vessels = coastal_scene.ground_truth.vessel_targets
    assert len(gt_vessels) == 4

    matched_gt_ids = set()
    for det in result.vessels:
        dr, dc = det.center_pixel
        best_gt = min(
            gt_vessels,
            key=lambda g: (g["center_pixel"][0] - dr) ** 2 + (g["center_pixel"][1] - dc) ** 2,
        )
        dist_px = np.sqrt(
            (best_gt["center_pixel"][0] - dr) ** 2 + (best_gt["center_pixel"][1] - dc) ** 2
        )
        assert dist_px < 2.0  # < 20 meters
        matched_gt_ids.add(best_gt["target_id"])

    assert len(matched_gt_ids) == 4


def test_clean_scene_false_positive_rejection(clean_ocean_scene: AnalysisReadySARScene):
    """Verify zero false alarms on an empty sea scene with land and moderate sea clutter."""
    detector = VesselDetector()
    result = detector.detect(clean_ocean_scene)

    assert result.total_vessels_detected == 0
    assert len(result.vessels) == 0


def test_ground_truth_blindness_and_independence(malacca_scene: AnalysisReadySARScene):
    """Verify detector never reads ground truth and operates identically without it."""
    # Create a clone of the scene with ground_truth stripped
    blind_scene = malacca_scene.model_copy(deep=True)
    blind_scene.ground_truth = None

    detector = VesselDetector()
    result_blind = detector.detect(blind_scene)
    result_orig = detector.detect(malacca_scene)

    assert result_blind.total_vessels_detected == result_orig.total_vessels_detected
    assert len(result_blind.vessels) == len(result_orig.vessels)

    for v_b, v_o in zip(result_blind.vessels, result_orig.vessels):
        assert v_b.center_pixel == v_o.center_pixel
        assert v_b.confidence == v_o.confidence
        assert v_b.estimated_length_m == v_o.estimated_length_m
        assert v_b.location.lat == v_o.location.lat
        assert v_b.location.lon == v_o.location.lon


def test_geographic_coordinate_validity(malacca_scene: AnalysisReadySARScene):
    """Verify all detected vessel centroids yield valid WGS-84 coordinates within scene bounds."""
    detector = VesselDetector()
    result = detector.detect(malacca_scene)

    bbox = malacca_scene.bbox
    for det in result.vessels:
        lat = det.location.lat
        lon = det.location.lon
        assert bbox.min_lat <= lat <= bbox.max_lat
        assert bbox.min_lon <= lon <= bbox.max_lon
        assert -90.0 <= lat <= 90.0
        assert -180.0 <= lon <= 180.0


def test_dimension_and_heading_plausibility(malacca_scene: AnalysisReadySARScene):
    """Verify estimated hull dimensions and heading plausibility against ground truth."""
    detector = VesselDetector()
    result = detector.detect(malacca_scene)

    # Sort detections by estimated length
    sorted_by_len = sorted(result.vessels, key=lambda v: v.estimated_length_m or 0.0)

    # Smallest vessel (VESSEL_005: 35m) vs Largest vessel (VESSEL_001: 280m)
    smallest_det = sorted_by_len[0]
    largest_det = sorted_by_len[-1]

    assert smallest_det.estimated_length_m < 50.0
    assert largest_det.estimated_length_m > 200.0
    assert largest_det.estimated_length_m > smallest_det.estimated_length_m * 4.0

    # For the largest vessel (container ship / tanker), heading orientation should align
    # with the 65 deg ground truth axis within 15 deg (modulo 180 deg)
    assert largest_det.estimated_heading_deg is not None
    angle = largest_det.estimated_heading_deg
    gt_angle = 65.0
    # Axis difference modulo 180 degrees
    diff180 = min(abs((angle - gt_angle + 90) % 180 - 90), abs((angle - gt_angle) % 180))
    assert diff180 < 15.0, f"Heading axis difference {diff180:.1f} deg exceeds 15 deg"


def test_explainability_flags_content(coastal_scene: AnalysisReadySARScene):
    """Verify explainability flags provide human-readable, diagnostic rationale."""
    detector = VesselDetector()
    result = detector.detect(coastal_scene)

    for det in result.vessels:
        flags = det.explainability_flags
        assert any("RCS contrast" in f for f in flags)
        assert any("Cross-channel peak" in f for f in flags)
        assert any("Land mask verified" in f for f in flags)


def test_vessel_detection_latency_benchmark(malacca_scene: AnalysisReadySARScene):
    """Verify end-to-end detection completes well within the 400ms CPU requirement (NFR-1)."""
    detector = VesselDetector()
    result = detector.detect(malacca_scene)

    # Processing latency must be under 400 ms for 512x512 SAR scene
    assert result.execution_time_ms < 400.0, f"Latency {result.execution_time_ms} ms exceeds 400 ms"
