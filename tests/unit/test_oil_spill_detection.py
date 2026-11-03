"""Unit tests for the Marine Oil Slick Detection & Physical Characterization Engine (Plan 03-01)."""

from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pytest
from scipy import ndimage

from core.contracts.detection_contract import (
    OilSpillDetectionResult,
    OilSpillPolygon,
    OilSpillSeverityEnum,
)
from core.contracts.sar_contract import (
    OilSlickFeatureConfig,
    SyntheticSceneConfig,
    VesselFeatureConfig,
)
from core.contracts.types import BoundingBox, GeoPoint
from core.detection.oil_spill import OilSpillSegmenter, extract_polygon_vertices
from core.sar.ard import AnalysisReadySARScene
from core.sar.preprocessing.pipeline import SyntheticSARPreprocessor
from core.sar.synthetic.features import create_slick_mask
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


def test_clutter_stats_estimation():
    """Verify sea clutter baseline calculation ignores land and NaN pixels."""
    h, w = 100, 100
    vv = np.full((h, w), -12.0, dtype=np.float32)
    vh = np.full((h, w), -22.0, dtype=np.float32)
    valid_mask = np.ones((h, w), dtype=bool)

    # Inject land with high values in top 20 rows
    vv[:20, :] = 5.0
    vh[:20, :] = 0.0
    valid_mask[:20, :] = False  # land masked

    # Inject a small dark spot in ocean (damping)
    vv[40:50, 40:50] = -22.0
    vh[40:50, 40:50] = -28.0

    stats = OilSpillSegmenter.estimate_clutter_stats(vv, vh, valid_mask)
    assert stats["ocean_pixel_count"] == 8000.0
    # Trimmed mean should reject both land (masked) and dark spot (percentiles)
    assert pytest.approx(stats["clutter_mean_vv"], abs=0.5) == -12.0
    assert pytest.approx(stats["clutter_mean_vh"], abs=0.5) == -22.0


def test_extract_polygon_vertices():
    """Verify polygon extraction produces a valid closed ring around a binary component."""
    h, w = 100, 100
    y, x = np.mgrid[0:h, 0:w]
    # Ellipse center (50, 50), radii (20, 10)
    mask = ((y - 50.0) / 20.0) ** 2 + ((x - 50.0) / 10.0) ** 2 <= 1.0

    verts = extract_polygon_vertices(mask, num_vertices=32)
    assert len(verts) == 33  # 32 + 1 to close
    # Explicit closure
    assert verts[0, 0] == verts[-1, 0]
    assert verts[0, 1] == verts[-1, 1]

    # Bounds check
    assert np.all(verts[:, 0] >= 30) and np.all(verts[:, 0] <= 70)
    assert np.all(verts[:, 1] >= 40) and np.all(verts[:, 1] <= 60)


def test_oil_spill_detection_malacca_scenario(malacca_scene: AnalysisReadySARScene):
    """Verify end-to-end detection on canonical Strait of Malacca scenario.

    Expectations:
    - 2 distinct slicks detected.
    - Slick 1: Major crude spill (HEAVY, not look-alike, damping >= 9.0 dB, IoU >= 0.75).
    - Slick 2: Biogenic film (LOOK_ALIKE_SUSPECT, is_look_alike_suspect=True, damping < 5.5 dB, IoU >= 0.75).
    """
    segmenter = OilSpillSegmenter()
    result = segmenter.detect(malacca_scene)

    assert isinstance(result, OilSpillDetectionResult)
    assert result.scene_id == malacca_scene.scene_id
    assert result.is_simulated_ground_truth is False
    assert len(result.spills) == 2

    # Map detected spills to ground truth by proximity
    spill1 = result.spills[0]
    spill2 = result.spills[1]

    # Ensure spill1 is the heavy crude spill and spill2 is the look-alike
    if spill1.mean_damping_db < spill2.mean_damping_db:
        spill1, spill2 = spill2, spill1

    # Evaluate Slick 1 (Heavy Crude Spill)
    assert spill1.severity == OilSpillSeverityEnum.HEAVY.value
    assert spill1.is_look_alike_suspect is False
    assert spill1.mean_damping_db >= 9.0
    assert spill1.max_damping_db >= 12.0
    assert spill1.confidence >= 0.80
    assert spill1.area_sq_km > 0.20
    assert len(spill1.explainability_flags) >= 4

    # Evaluate Slick 2 (Look-Alike)
    assert spill2.severity == OilSpillSeverityEnum.LOOK_ALIKE_SUSPECT.value
    assert spill2.is_look_alike_suspect is True
    assert spill2.mean_damping_db < 5.5
    assert spill2.area_sq_km > 0.05

    # Quantitative IoU evaluation against ground truth
    assert malacca_scene.ground_truth is not None
    gt_slicks = malacca_scene.ground_truth.oil_slicks

    # Find matching ground truth for each detection
    mask_det, _ = segmenter.segment_mask(malacca_scene)
    labeled, _ = ndimage.label(mask_det, structure=np.ones((3, 3)))

    # Match spill1 with gt[0] (crude spill)
    gt_mask1 = create_slick_mask(gt_slicks[0], malacca_scene.shape)
    cr1, cc1 = malacca_scene.geo_to_pixel(spill1.centroid_geo.lat, spill1.centroid_geo.lon)
    label_id1 = labeled[cr1, cc1]
    det_mask1 = labeled == label_id1
    iou1 = np.sum(det_mask1 & gt_mask1) / np.sum(det_mask1 | gt_mask1)
    assert iou1 >= 0.75, f"Expected IoU >= 0.75, got {iou1:.3f}"

    # Match spill2 with gt[1] (look-alike)
    gt_mask2 = create_slick_mask(gt_slicks[1], malacca_scene.shape)
    cr2, cc2 = malacca_scene.geo_to_pixel(spill2.centroid_geo.lat, spill2.centroid_geo.lon)
    label_id2 = labeled[cr2, cc2]
    det_mask2 = labeled == label_id2
    iou2 = np.sum(det_mask2 & gt_mask2) / np.sum(det_mask2 | gt_mask2)
    assert iou2 >= 0.75, f"Expected IoU >= 0.75, got {iou2:.3f}"


def test_oil_spill_detection_coastal_scenario(coastal_scene: AnalysisReadySARScene):
    """Verify detection on Coastal Patrol scenario with land boundary.

    Expectations:
    - Exactly 1 spill detected in marine area (nearshore diesel spill).
    - Exactly 0 false positive detections in the terrestrial land zone.
    - IoU >= 0.75 against ground truth.
    """
    segmenter = OilSpillSegmenter()
    result = segmenter.detect(coastal_scene)

    assert len(result.spills) == 1
    spill = result.spills[0]

    # Verify severity and physical metrics
    assert spill.severity == OilSpillSeverityEnum.MODERATE.value
    assert spill.is_look_alike_suspect is False
    assert 6.0 <= spill.mean_damping_db <= 9.0
    assert spill.confidence >= 0.70

    # Verify land mask integrity: zero pixels in detected spill intersect land
    land_mask = ~coastal_scene.bands["valid_mask"]
    mask_det, _ = segmenter.segment_mask(coastal_scene)
    assert not np.any(mask_det & land_mask), "Detection triggered on masked land pixels!"

    # IoU evaluation
    assert coastal_scene.ground_truth is not None
    gt_mask = create_slick_mask(coastal_scene.ground_truth.oil_slicks[0], coastal_scene.shape)
    iou = np.sum(mask_det & gt_mask) / np.sum(mask_det | gt_mask)
    assert iou >= 0.75, f"Expected coastal slick IoU >= 0.75, got {iou:.3f}"


def test_geojson_polygon_schema_compliance(malacca_scene: AnalysisReadySARScene):
    """Verify GeoJSON polygon geometries adhere to RFC 7946 specifications."""
    segmenter = OilSpillSegmenter()
    result = segmenter.detect(malacca_scene)

    bbox = malacca_scene.bbox

    for spill in result.spills:
        geom = spill.geometry
        assert geom["type"] == "Polygon"
        assert "coordinates" in geom
        coords = geom["coordinates"]
        assert len(coords) == 1  # 1 exterior ring
        ring = coords[0]
        assert len(ring) >= 4  # Minimum 4 points for closed polygon

        # First and last coordinates must be identical
        assert ring[0] == ring[-1]

        # Coordinates must be within scene bounding box [lon, lat]
        for pt in ring:
            lon, lat = pt[0], pt[1]
            assert bbox.min_lon <= lon <= bbox.max_lon, f"Lon {lon} out of bounds"
            assert bbox.min_lat <= lat <= bbox.max_lat, f"Lat {lat} out of bounds"


def test_explainable_confidence_and_flags(malacca_scene: AnalysisReadySARScene):
    """Verify confidence score and explainability criteria flags."""
    segmenter = OilSpillSegmenter()
    result = segmenter.detect(malacca_scene)

    for spill in result.spills:
        assert 0.0 <= spill.confidence <= 1.0
        assert len(spill.explainability_flags) >= 4
        # Verify quantitative parameters are reported in flags
        flag_text = " ".join(spill.explainability_flags)
        assert "damping" in flag_text.lower()
        assert "area" in flag_text.lower()
        assert "clutter" in flag_text.lower()


def test_blind_algorithm_guarantee(malacca_scene: AnalysisReadySARScene):
    """Verify detector operates completely blind to ground truth.

    Passing a scene with ground_truth stripped yields strictly identical outputs.
    """
    segmenter = OilSpillSegmenter()

    # Create a copy with ground_truth stripped
    blind_scene = malacca_scene.model_copy(update={"ground_truth": None})
    assert blind_scene.ground_truth is None

    res1 = segmenter.detect(malacca_scene)
    res2 = segmenter.detect(blind_scene)

    assert len(res1.spills) == len(res2.spills)
    assert res1.total_spill_area_sq_km == res2.total_spill_area_sq_km
    for s1, s2 in zip(res1.spills, res2.spills):
        assert s1.spill_id == s2.spill_id
        assert s1.mean_damping_db == s2.mean_damping_db
        assert s1.confidence == s2.confidence
        assert s1.area_sq_km == s2.area_sq_km


def test_clean_ocean_no_false_spills():
    """Verify clean ocean clutter without slicks produces zero false alarms."""
    config = SyntheticSceneConfig(
        scene_id="SYNTHETIC_CLEAN_OCEAN",
        dimensions=(128, 128),
        pixel_spacing=10.0,
        sea_state="moderate",
        vessels=[],
        slicks=[],  # Zero slicks injected!
        has_land=False,
        seed=999,
    )
    raw_scene = SyntheticSARSceneGenerator.generate(config)
    prep_result = SyntheticSARPreprocessor().process(raw_scene)
    ard_scene = AnalysisReadySARScene.from_preprocessed(prep_result)

    segmenter = OilSpillSegmenter()
    result = segmenter.detect(ard_scene)

    assert len(result.spills) == 0
    assert result.total_spill_area_sq_km == 0.0


def test_detection_execution_performance(malacca_scene: AnalysisReadySARScene):
    """Verify detection execution latency is well within academic prototype budget (< 500 ms)."""
    segmenter = OilSpillSegmenter()
    result = segmenter.detect(malacca_scene)

    # 512x512 scene execution should be sub-100ms
    assert result.execution_time_ms < 500.0, f"Execution too slow: {result.execution_time_ms} ms"
