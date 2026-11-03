"""Unit tests for the Unified SAR Detection Pipeline & Visual Overlays (Plan 03-03)."""

from datetime import datetime, timezone
import json
from pathlib import Path
import numpy as np
from PIL import Image
import pytest

from core.contracts.detection_contract import (
    OilSpillPolygon,
    SARSceneDetections,
    VesselDetection,
)
from core.contracts.types import BoundingBox, GeoPoint
from core.detection.pipeline import SARDetectorPipeline, SARFeatureDetector
from core.detection.visualizer import DetectionOverlayGenerator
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


def test_pipeline_initialization():
    """Verify SARDetectorPipeline initializes with default and custom hyperparameters."""
    pipeline = SARDetectorPipeline(proximity_threshold_km=3.0)
    assert pipeline.proximity_threshold_km == 3.0
    assert pipeline.spill_segmenter is not None
    assert pipeline.vessel_detector is not None

    # Check alias
    assert SARFeatureDetector is SARDetectorPipeline


def test_pipeline_execution_malacca(malacca_scene: AnalysisReadySARScene):
    """Verify end-to-end detection on canonical Strait of Malacca scene.

    Acceptance Criteria:
    - Returns valid SARSceneDetections container.
    - Exactly 6 vessels detected.
    - Exactly 2 slicks detected (1 confirmed crude spill, 1 look-alike suspect).
    - Latency well within < 1.0 second CPU budget.
    - Demarcated as algorithmic output (is_simulated_ground_truth=False).
    """
    pipeline = SARDetectorPipeline()
    detections = pipeline.detect(malacca_scene)

    assert isinstance(detections, SARSceneDetections)
    assert detections.scene_id == malacca_scene.scene_id
    assert detections.detection_time == malacca_scene.acquisition_time
    assert detections.is_simulated_ground_truth is False

    # Detection counts
    assert detections.total_vessels == 6
    assert len(detections.vessels) == 6
    assert detections.total_spills == 2
    assert len(detections.oil_spills) == 2
    assert detections.total_spill_area_sq_km > 0.0

    # Latency check: 512x512 processing should be under 500 ms (budget: 1000 ms)
    assert detections.execution_time_ms < 1000.0, f"Latency {detections.execution_time_ms} ms exceeded 1.0s"

    # Metadata and bounding box
    assert detections.bbox is not None
    assert detections.bbox.min_lat == malacca_scene.bbox.min_lat
    assert "pipeline_version" in detections.algorithm_metadata


def test_vessel_spill_proximity_correlation(malacca_scene: AnalysisReadySARScene):
    """Verify proximity analysis flags vessels operating adjacent to oil slicks (suspect polluters)."""
    pipeline = SARDetectorPipeline(proximity_threshold_km=10.0)
    detections = pipeline.detect(malacca_scene)

    correlations = detections.vessel_spill_correlations
    assert len(correlations) > 0

    # First entry should be the closest vessel-spill pair
    closest = correlations[0]
    assert "vessel_id" in closest
    assert "spill_id" in closest
    assert "distance_km" in closest
    assert "distance_nm" in closest
    assert "is_adjacent" in closest

    # Verify correlations are sorted ascending by distance
    distances = [c["distance_km"] for c in correlations]
    assert distances == sorted(distances)

    # Check that adjacent vessel explainability flags include proximity hint
    adjacent_pairs = [c for c in correlations if c["is_adjacent"]]
    assert len(adjacent_pairs) > 0
    adj_vessel_ids = {c["vessel_id"] for c in adjacent_pairs}

    for v in detections.vessels:
        if v.detection_id in adj_vessel_ids:
            flag_texts = " ".join(v.explainability_flags)
            assert "adjacent to spill" in flag_texts.lower()


def test_phase4_export_contract_interface(malacca_scene: AnalysisReadySARScene):
    """Verify Phase 4 AIS correlation handoff interface."""
    pipeline = SARDetectorPipeline()
    detections = pipeline.detect(malacca_scene)

    # 1. to_vessel_candidate_records
    candidates = detections.to_vessel_candidate_records()
    assert len(candidates) == 6
    for cand in candidates:
        assert isinstance(cand, VesselDetection)
        assert cand.detection_id
        assert cand.location is not None
        assert 0.0 <= cand.confidence <= 1.0
        assert cand.detection_time == malacca_scene.acquisition_time
        assert cand.is_simulated_ground_truth is False

    # 2. calculate_vessel_spill_distances
    corr = detections.calculate_vessel_spill_distances(proximity_threshold_km=5.0)
    assert len(corr) == len(detections.vessels) * len(detections.oil_spills)


def test_geojson_serialization(malacca_scene: AnalysisReadySARScene, tmp_path: Path):
    """Verify RFC 7946 GeoJSON export and multi-layer feature collections."""
    pipeline = SARDetectorPipeline()
    detections = pipeline.detect(malacca_scene)

    # Vessels GeoJSON
    v_geojson = detections.to_geojson_feature_collection(layer="vessels")
    assert v_geojson["type"] == "FeatureCollection"
    assert len(v_geojson["features"]) == 6
    for f in v_geojson["features"]:
        assert f["geometry"]["type"] == "Point"
        assert f["properties"]["feature_type"] == "vessel"

    # Spills GeoJSON
    s_geojson = detections.to_geojson_feature_collection(layer="spills")
    assert s_geojson["type"] == "FeatureCollection"
    assert len(s_geojson["features"]) == 2
    for f in s_geojson["features"]:
        assert f["geometry"]["type"] in ("Polygon", "MultiPolygon")
        assert f["properties"]["feature_type"] == "oil_spill"

    # Combined GeoJSON
    all_geojson = detections.to_geojson_feature_collection(layer="all")
    assert len(all_geojson["features"]) == 8


def test_save_and_load_detections(malacca_scene: AnalysisReadySARScene, tmp_path: Path):
    """Verify saving detections to disk and reconstructing identical SARSceneDetections."""
    pipeline = SARDetectorPipeline()
    detections = pipeline.detect(malacca_scene)

    out_dir = detections.save_detections(tmp_path)
    assert (out_dir / "detections.json").exists()
    assert (out_dir / "vessels.geojson").exists()
    assert (out_dir / "spills.geojson").exists()
    assert (out_dir / "all_detections.geojson").exists()

    # Load from directory
    loaded = SARSceneDetections.load_detections(out_dir)
    assert loaded.scene_id == detections.scene_id
    assert loaded.total_vessels == detections.total_vessels
    assert loaded.total_spills == detections.total_spills
    assert loaded.total_spill_area_sq_km == detections.total_spill_area_sq_km
    assert loaded.is_simulated_ground_truth is False

    # Load directly from file path
    loaded_file = SARSceneDetections.load_detections(out_dir / "detections.json")
    assert loaded_file.scene_id == detections.scene_id


def test_blind_execution_guarantee(malacca_scene: AnalysisReadySARScene):
    """Verify pipeline executes strictly blind without reading ground truth."""
    pipeline = SARDetectorPipeline()

    # Create scene with stripped ground truth
    blind_scene = malacca_scene.model_copy(update={"ground_truth": None})
    assert blind_scene.ground_truth is None

    res1 = pipeline.detect(malacca_scene)
    res2 = pipeline.detect(blind_scene)

    assert res1.total_vessels == res2.total_vessels
    assert res1.total_spills == res2.total_spills
    assert res1.total_spill_area_sq_km == res2.total_spill_area_sq_km
    for v1, v2 in zip(res1.vessels, res2.vessels):
        assert v1.detection_id == v2.detection_id
        assert v1.confidence == v2.confidence
        assert v1.location.lat == v2.location.lat
        assert v1.location.lon == v2.location.lon


def test_visual_overlay_rendering(malacca_scene: AnalysisReadySARScene, tmp_path: Path):
    """Verify visual overlay array generation and PNG persistence."""
    pipeline = SARDetectorPipeline()
    detections = pipeline.detect(malacca_scene)

    # 1. Render overlay NumPy array
    overlay_arr = DetectionOverlayGenerator.render_overlay_array(
        malacca_scene,
        detections,
        include_banner=True,
        include_legend=True,
    )
    assert isinstance(overlay_arr, np.ndarray)
    assert overlay_arr.shape == (512, 512, 3)
    assert overlay_arr.dtype == np.uint8

    # 2. Save overlay PNG
    out_png = tmp_path / "overlay.png"
    saved_path = DetectionOverlayGenerator.save_overlay_png(
        malacca_scene,
        detections,
        out_png,
    )
    assert saved_path.exists()
    assert saved_path.stat().st_size > 10000

    # Verify Pillow can open it and inspect dimensions
    with Image.open(saved_path) as img:
        assert img.size == (512, 512)
        assert img.mode == "RGB"
        # Verify embedded PNG text metadata
        assert img.info.get("System") == "Sentinel Eye v1.0 Detection Engine"
        assert img.info.get("TotalVessels") == "6"
        assert img.info.get("TotalSpills") == "2"


def test_process_and_save_workflow(coastal_scene: AnalysisReadySARScene, tmp_path: Path):
    """Verify process_and_save convenience helper writes all artifacts."""
    pipeline = SARDetectorPipeline()
    detections, overlay_path = pipeline.process_and_save(
        scene=coastal_scene,
        output_dir=tmp_path / "coastal_detections",
        save_overlay=True,
    )

    assert detections.total_vessels == 4
    assert detections.total_spills == 1
    assert overlay_path is not None
    assert overlay_path.exists()
    assert (tmp_path / "coastal_detections" / "detections.json").exists()
    assert (tmp_path / "coastal_detections" / "vessels.geojson").exists()
    assert (tmp_path / "coastal_detections" / "spills.geojson").exists()
