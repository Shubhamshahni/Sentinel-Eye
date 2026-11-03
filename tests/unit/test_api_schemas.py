"""Unit tests for Pydantic API schemas, validation constraints, and serialization."""

import pytest
from pydantic import ValidationError

from backend.app.schemas.common_schema import (
    ProvenanceResponse,
    STANDARD_SYNTHETIC_DISCLAIMER,
    StandardErrorResponse,
)
from backend.app.schemas.correlation_schema import (
    CorrelatedVesselSummary,
    CorrelationRunRequest,
    CorrelationSummaryResponse,
    SuspicionScoreBreakdown,
)
from backend.app.schemas.detection_schema import (
    DetectionRunRequest,
    DetectionSummaryResponse,
    OilSpillSummary,
    VesselTargetSummary,
)
from backend.app.schemas.drift_schema import (
    DriftRunRequest,
    DriftSummaryResponse,
    VesselCompatibilitySummary,
)
from backend.app.schemas.scene_schema import (
    SceneBoundingBox,
    SceneDetailResponse,
    SceneListResponse,
    SceneSummary,
)


def test_provenance_defaults():
    """Verify default synthetic demonstration provenance and non-attribution notice."""
    p = ProvenanceResponse()
    assert p.is_synthetic is True
    assert p.provenance == "SYNTHETIC_SIMULATION"
    assert "ACADEMIC PROTOTYPE NOTICE" in p.disclaimer
    assert "legal proof" in p.disclaimer


def test_scene_schemas():
    """Verify scene listing, bounding box, and detail schemas."""
    bbox = SceneBoundingBox(min_lat=1.0, min_lon=103.0, max_lat=1.5, max_lon=104.0)
    assert bbox.min_lat == 1.0

    summary = SceneSummary(
        scenario_key="strait_of_malacca_spill",
        scene_id="SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA",
        name="Strait of Malacca Scenario",
        center_lat=1.28,
        center_lon=103.85,
        dimensions=[512, 512],
        pixel_spacing_m=10.0,
        sea_state="moderate",
        has_land=True,
        preview_endpoint="/api/v1/scenes/strait_of_malacca_spill/preview",
    )
    assert summary.scenario_key == "strait_of_malacca_spill"

    list_resp = SceneListResponse(scenes=[summary], total=1)
    assert list_resp.total == 1
    assert list_resp.provenance.is_synthetic is True

    detail_resp = SceneDetailResponse(
        **summary.model_dump(),
        bbox=bbox,
    )
    assert detail_resp.satellite == "Sentinel-1"
    assert detail_resp.mode == "IW GRDH"
    assert detail_resp.bbox.max_lat == 1.5


def test_detection_run_request_validation():
    """Verify validation boundaries and defaults for DetectionRunRequest."""
    req = DetectionRunRequest(scene_id="strait_of_malacca_spill")
    assert req.scene_id == "strait_of_malacca_spill"
    assert req.force_recompute is False
    assert req.proximity_threshold_km == 5.0

    # Validation failure: proximity threshold too low (< 0.1 km)
    with pytest.raises(ValidationError):
        DetectionRunRequest(scene_id="strait_of_malacca_spill", proximity_threshold_km=0.01)

    # Validation failure: proximity threshold too high (> 50 km)
    with pytest.raises(ValidationError):
        DetectionRunRequest(scene_id="strait_of_malacca_spill", proximity_threshold_km=55.0)


def test_detection_summary_response_serialization():
    """Verify DetectionSummaryResponse serialization and field mappings."""
    spill = OilSpillSummary(
        spill_id="SPILL_001",
        confidence=0.92,
        area_sq_km=2.45,
        mean_damping_db=6.5,
        is_look_alike=False,
        classification="Confirmed Marine Oil Slick",
        centroid_lat=1.28,
        centroid_lon=103.85,
    )
    vessel = VesselTargetSummary(
        vessel_id="VESSEL_001",
        lat=1.27,
        lon=103.84,
        confidence=0.88,
    )
    resp = DetectionSummaryResponse(
        scene_id="SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA",
        scenario_key="strait_of_malacca_spill",
        spill_count=1,
        total_spill_area_sq_km=2.45,
        vessel_count=1,
        execution_time_ms=12.5,
        cached_result_used=True,
        spills=[spill],
        vessels=[vessel],
        overlay_url="/api/v1/detections/strait_of_malacca_spill/overlay",
        geojson_url="/api/v1/detections/strait_of_malacca_spill/geojson",
    )
    data = resp.model_dump()
    assert data["spill_count"] == 1
    assert data["cached_result_used"] is True
    assert data["provenance"]["is_synthetic"] is True


def test_correlation_run_request_validation():
    """Verify validation boundaries and defaults for CorrelationRunRequest."""
    req = CorrelationRunRequest(scene_id="strait_of_malacca_spill")
    assert req.force_recompute is False
    assert req.coverage_status == "COVERAGE_UNAVAILABLE"
    assert req.max_association_distance_m is None

    # Custom valid distance
    req_custom = CorrelationRunRequest(
        scene_id="strait_of_malacca_spill",
        max_association_distance_m=5000.0,
    )
    assert req_custom.max_association_distance_m == 5000.0

    # Validation failure: distance out of bounds (< 100m)
    with pytest.raises(ValidationError):
        CorrelationRunRequest(scene_id="strait_of_malacca_spill", max_association_distance_m=50.0)


def test_correlation_summary_response_serialization():
    """Verify CorrelationSummaryResponse serialization and fields."""
    vessel = CorrelatedVesselSummary(
        vessel_id="VESSEL_001",
        mmsi="123456789",
        vessel_name="TEST_VESSEL",
        classification="CORRELATED_VESSEL",
        carriage_obligation="MANDATORY_SOLAS_CLASS_A",
        scores=SuspicionScoreBreakdown(proximity=80.0, total_suspicion=75.0),
        investigative_tier="HIGH",
    )
    resp = CorrelationSummaryResponse(
        scene_id="SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA",
        scenario_key="strait_of_malacca_spill",
        matched_vessels_count=1,
        dark_vessels_count=0,
        cached_result_used=True,
        execution_time_ms=8.0,
        top_candidate=vessel,
        correlated_vessels=[vessel],
        geojson_url="/api/v1/correlation/strait_of_malacca_spill/geojson",
    )
    data = resp.model_dump()
    assert data["matched_vessels_count"] == 1
    assert data["top_candidate"]["mmsi"] == "123456789"


def test_drift_run_request_validation():
    """Verify DriftRunRequest boundaries and validation errors."""
    req = DriftRunRequest(scene_id="strait_of_malacca_spill")
    assert req.lookback_hours == 4.0
    assert req.forecast_hours == 12.0
    assert req.wind_speed_mps == 5.0
    assert req.wind_dir_deg == 240.0
    assert req.num_particles == 50

    # Lookback hours out of bounds (< 0.5)
    with pytest.raises(ValidationError):
        DriftRunRequest(scene_id="strait_of_malacca_spill", lookback_hours=0.1)

    # Forecast hours out of bounds (> 72)
    with pytest.raises(ValidationError):
        DriftRunRequest(scene_id="strait_of_malacca_spill", forecast_hours=80.0)

    # Wind speed out of bounds (< 0 or > 40)
    with pytest.raises(ValidationError):
        DriftRunRequest(scene_id="strait_of_malacca_spill", wind_speed_mps=-1.0)

    # Wind direction out of bounds (> 360)
    with pytest.raises(ValidationError):
        DriftRunRequest(scene_id="strait_of_malacca_spill", wind_dir_deg=400.0)


def test_drift_summary_response_serialization():
    """Verify DriftSummaryResponse serialization."""
    cand = VesselCompatibilitySummary(
        vessel_id="VESSEL_001",
        mmsi="123456789",
        vessel_name="TANKER_ALPHA",
        cpa_distance_km=0.85,
        joint_uncertainty_km=1.2,
        normalized_uncertainty_ratio=0.71,
        drift_compatibility_score=85.0,
        compatibility_tier="STRONG_COMPATIBILITY",
        suspicion_priority_score=75.0,
        combined_priority_score=81.0,
    )
    resp = DriftSummaryResponse(
        simulation_id="DRIFT_TEST_001",
        scene_id="SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA",
        scenario_key="strait_of_malacca_spill",
        spill_id="SPILL_001",
        forward_steps=24,
        backward_origin_zones_count=8,
        execution_time_ms=9.5,
        cached_result_used=True,
        top_candidate=cand,
        ranked_candidates=[cand],
        geojson_trajectories_url="/api/v1/drift/strait_of_malacca_spill/geojson?layer=drift_trajectories",
        geojson_compatibility_url="/api/v1/drift/strait_of_malacca_spill/geojson?layer=source_compatibility",
    )
    data = resp.model_dump()
    assert data["forward_steps"] == 24
    assert data["top_candidate"]["compatibility_tier"] == "STRONG_COMPATIBILITY"
    assert data["provenance"]["is_synthetic"] is True
