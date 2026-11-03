"""Unit tests for modular REST API routers (Scenes, Detections, Correlation, Drift) and GeoJSON layer serving."""

import json
from pathlib import Path
import pytest

from backend.app.api.v1.correlation import (
    get_correlation_geojson,
    get_correlation_summary,
    run_correlation,
)
from backend.app.api.v1.detections import (
    get_detection_geojson,
    get_detection_overlay,
    get_detection_summary,
    run_detection,
)
from backend.app.api.v1.drift import (
    get_drift_geojson,
    get_drift_summary,
    run_drift,
)
from backend.app.api.v1.scenes import (
    get_scene,
    get_scene_preview,
    list_scenes,
)
from backend.app.core.errors import ResourceNotFoundError
from backend.app.schemas.correlation_schema import CorrelationRunRequest
from backend.app.schemas.detection_schema import DetectionRunRequest
from backend.app.schemas.drift_schema import DriftRunRequest
from backend.app.services.scene_service import SceneService


# ---------------------------------------------------------------------------
# Scenes Router Tests
# ---------------------------------------------------------------------------

def test_list_scenes_catalog():
    """Verify listing canonical SAR surveillance scenarios."""
    scene_service = SceneService()
    resp = list_scenes(scene_service=scene_service)
    assert resp.total >= 2
    keys = [s.scenario_key for s in resp.scenes]
    assert "strait_of_malacca_spill" in keys
    assert "coastal_patrol" in keys
    assert resp.provenance.is_synthetic is True


def test_get_scene_details_and_not_found():
    """Verify scenario detail retrieval and 404 for unknown identifier."""
    scene_service = SceneService()
    detail = get_scene(scene_id="strait_of_malacca_spill", scene_service=scene_service)
    assert detail.scenario_key == "strait_of_malacca_spill"
    assert detail.bbox.min_lat < detail.bbox.max_lat
    assert detail.bbox.min_lon < detail.bbox.max_lon
    assert detail.satellite == "Sentinel-1"

    with pytest.raises(ResourceNotFoundError):
        get_scene(scene_id="nonexistent_scene_xyz", scene_service=scene_service)


def test_get_scene_preview():
    """Verify streaming false-color preview image file response."""
    scene_service = SceneService()
    file_resp = get_scene_preview(scene_id="strait_of_malacca_spill", scene_service=scene_service)
    assert file_resp.media_type == "image/png"
    assert Path(file_resp.path).exists()

    with pytest.raises(ResourceNotFoundError):
        get_scene_preview(scene_id="nonexistent_scene_xyz", scene_service=scene_service)


# ---------------------------------------------------------------------------
# Detections Router Tests
# ---------------------------------------------------------------------------

def test_run_detection_cache_reuse():
    """Verify detection endpoint reuses pre-computed cache when force_recompute=False."""
    scene_service = SceneService()
    req = DetectionRunRequest(scene_id="strait_of_malacca_spill", force_recompute=False)
    resp = run_detection(req=req, scene_service=scene_service)

    assert resp.scenario_key == "strait_of_malacca_spill"
    assert resp.spill_count >= 1
    assert resp.vessel_count >= 1
    assert resp.cached_result_used is True
    # Cached retrieval should be fast (< 50 ms)
    assert resp.execution_time_ms < 50.0


def test_get_detection_summary_and_not_found():
    """Verify getting pre-computed detection summary."""
    scene_service = SceneService()
    summary = get_detection_summary(scene_id="strait_of_malacca_spill", scene_service=scene_service)
    assert summary.scenario_key == "strait_of_malacca_spill"
    assert summary.cached_result_used is True
    assert len(summary.spills) >= 1

    with pytest.raises(ResourceNotFoundError):
        get_detection_summary(scene_id="nonexistent_scene_xyz", scene_service=scene_service)


def test_get_detection_overlay():
    """Verify streaming detection overlay PNG."""
    scene_service = SceneService()
    file_resp = get_detection_overlay(scene_id="strait_of_malacca_spill", scene_service=scene_service)
    assert file_resp.media_type == "image/png"
    assert Path(file_resp.path).exists()


def test_get_detection_geojson_layers():
    """Verify streaming RFC 7946 GeoJSON layers for all, spills, and vessels."""
    scene_service = SceneService()

    for layer in ["all", "spills", "vessels"]:
        resp = get_detection_geojson(
            scene_id="strait_of_malacca_spill",
            layer=layer,
            scene_service=scene_service,
        )
        assert resp.media_type == "application/geo+json"
        body = json.loads(resp.body.decode("utf-8"))
        assert body["type"] == "FeatureCollection"
        assert isinstance(body["features"], list)


# ---------------------------------------------------------------------------
# AIS Correlation Router Tests
# ---------------------------------------------------------------------------

def test_run_correlation_and_cache_reuse():
    """Verify AIS correlation execution and cache reuse."""
    scene_service = SceneService()
    req = CorrelationRunRequest(scene_id="strait_of_malacca_spill", force_recompute=False)
    resp1 = run_correlation(req=req, scene_service=scene_service)
    assert resp1.scenario_key == "strait_of_malacca_spill"
    assert resp1.matched_vessels_count >= 1

    # Second call should reuse cached result
    resp2 = run_correlation(req=req, scene_service=scene_service)
    assert resp2.cached_result_used is True
    assert resp2.execution_time_ms < 50.0


def test_get_correlation_summary_and_geojson():
    """Verify AIS correlation summary and GeoJSON layer streaming."""
    scene_service = SceneService()
    summary = get_correlation_summary(scene_id="strait_of_malacca_spill", scene_service=scene_service)
    assert summary.scenario_key == "strait_of_malacca_spill"
    assert summary.top_candidate is not None

    for layer in ["correlated_vessels", "dark_vessels"]:
        resp = get_correlation_geojson(
            scene_id="strait_of_malacca_spill",
            layer=layer,
            scene_service=scene_service,
        )
        assert resp.media_type == "application/geo+json"
        body = json.loads(resp.body.decode("utf-8"))
        assert body["type"] == "FeatureCollection"

    with pytest.raises(ResourceNotFoundError):
        get_correlation_summary(scene_id="nonexistent_scene_xyz", scene_service=scene_service)


# ---------------------------------------------------------------------------
# Ocean Drift Router Tests
# ---------------------------------------------------------------------------

def test_run_drift_and_cache_reuse():
    """Verify ocean drift simulation execution and cache reuse."""
    scene_service = SceneService()
    req = DriftRunRequest(
        scene_id="strait_of_malacca_spill",
        force_recompute=False,
        lookback_hours=2.0,
        forecast_hours=6.0,
    )
    resp1 = run_drift(req=req, scene_service=scene_service)
    assert resp1.scenario_key == "strait_of_malacca_spill"
    assert resp1.forward_steps > 0
    assert len(resp1.ranked_candidates) >= 1

    # Second call must reuse cache
    resp2 = run_drift(req=req, scene_service=scene_service)
    assert resp2.cached_result_used is True
    assert resp2.execution_time_ms < 50.0


def test_get_drift_summary_and_geojson():
    """Verify drift summary retrieval and GeoJSON trajectory streaming."""
    scene_service = SceneService()
    summary = get_drift_summary(scene_id="strait_of_malacca_spill", scene_service=scene_service)
    assert summary.scenario_key == "strait_of_malacca_spill"
    assert summary.cached_result_used is True

    for layer in ["drift_trajectories", "source_compatibility"]:
        resp = get_drift_geojson(
            scene_id="strait_of_malacca_spill",
            layer=layer,
            scene_service=scene_service,
        )
        assert resp.media_type == "application/geo+json"
        body = json.loads(resp.body.decode("utf-8"))
        assert body["type"] == "FeatureCollection"

    with pytest.raises(ResourceNotFoundError):
        get_drift_summary(scene_id="nonexistent_scene_xyz", scene_service=scene_service)
