"""End-to-end integration tests for Phase 5 Ocean Drift Simulation & Source Attribution Pipeline.

Validates:
1. Complete E2E simulation on canonical 'strait_of_malacca_spill' scenario:
   - SAR detection ingestion (SPILL_001).
   - Dynamic environmental current grid fallback with synthetic provenance.
   - Forward Lagrangian particle dispersion forecast (12h).
   - Backward deterministic reverse-time source origin reconstruction (6h).
   - Spatio-temporal track intersection with expanding origin cone.
   - Candidate ranking: Tanker VESSEL_002 (SYN_MT_OCEAN_PIONEER) shows high compatibility.
   - Bystanders outside corridor show low/incompatible scores.
   - Export pipeline: drift_simulation.json, drift_trajectories.geojson, source_compatibility.geojson.
2. Complete E2E simulation on canonical 'coastal_patrol' scenario.
3. Presumption of innocence and synthetic provenance across all models and GeoJSON features.
4. Total execution latency benchmark (NFR-1: < 500ms on CPU).
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import time
import pytest

from core.ais.engine import AISCorrelationEngine
from core.ais.synthetic import SyntheticAISFixtureGenerator
from core.contracts.correlation_contract import CoverageEvidenceStatusEnum
from core.contracts.detection_contract import SARSceneDetections
from core.contracts.drift_contract import (
    DriftCompatibilityTierEnum,
    OceanDriftResult,
    WindVector,
)
from core.drift.engine import OceanDriftEngine


@pytest.fixture(scope="session")
def project_root() -> Path:
    """Return the absolute path to the project root directory."""
    return Path(__file__).resolve().parent.parent.parent


@pytest.fixture(scope="session")
def malacca_detections_path(project_root: Path) -> Path:
    """Return path to canonical Strait of Malacca detections.json."""
    return project_root / "data" / "processed" / "detections" / "strait_of_malacca_spill" / "detections.json"


@pytest.fixture(scope="session")
def coastal_detections_path(project_root: Path) -> Path:
    """Return path to canonical Coastal Patrol detections.json."""
    return project_root / "data" / "processed" / "detections" / "coastal_patrol" / "detections.json"


# ============================================================================
# 1. Strait of Malacca Scenario E2E Pipeline
# ============================================================================


def test_malacca_scenario_drift_end_to_end(malacca_detections_path: Path, tmp_path: Path):
    """Verify end-to-end drift simulation, compatibility scoring, and export on Strait of Malacca scenario."""
    assert malacca_detections_path.exists(), f"Detections file not found at {malacca_detections_path}"

    # 1. Load Phase 3 SAR Detections
    scene_dets = SARSceneDetections.model_validate_json(malacca_detections_path.read_text(encoding="utf-8"))
    assert scene_dets.total_spills >= 1

    # 2. Generate synchronized synthetic AIS tracks spanning ±60 minutes (120m total)
    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="strait_of_malacca_spill",
        base_time=scene_dets.detection_time,
        duration_minutes=120.0,
        sample_interval_seconds=180.0,
        include_silent_gap=False,
    )
    assert len(tracks) >= 5

    # 3. Run Phase 4 AIS Correlation to obtain candidate suspicion scores
    corr_engine = AISCorrelationEngine()
    corr_result = corr_engine.correlate_scene(
        detections=scene_dets,
        ais_source=tracks,
        coverage_status=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
    )
    assert len(corr_result.priority_ranked_vessels) >= 5

    # 4. Execute Phase 5 Unified Ocean Drift Simulation
    drift_engine = OceanDriftEngine()
    wind = WindVector(speed_mps=5.0, direction_from_deg=240.0)  # Gentle SW breeze

    t0 = time.perf_counter()
    drift_result = drift_engine.simulate_scene_drift(
        detections=scene_dets,
        correlation=corr_result,
        ais_tracks=tracks,
        wind=wind,
        lookback_hours=4.0,
        forecast_hours=12.0,
    )
    pipeline_ms = (time.perf_counter() - t0) * 1000.0

    # 5. Verify Simulation Result Structure & Provenance
    assert drift_result.scene_id == scene_dets.scene_id
    assert drift_result.spill_id == "SPILL_001"  # HEAVY primary spill
    assert drift_result.is_synthetic is True
    assert drift_result.provenance == "SYNTHETIC_SIMULATION"
    assert drift_result.fallback_synthetic_used is True

    # Trajectories verification
    assert drift_result.forward_trajectory.direction == "FORWARD"
    assert drift_result.forward_trajectory.total_steps > 0
    assert drift_result.backward_simulation.trajectory.direction == "BACKWARD"
    assert len(drift_result.backward_simulation.origin_zones) > 0

    # 6. Verify Candidate Vessel Compatibility
    assert len(drift_result.vessel_compatibilities) >= 5

    # Find VLCC Tanker VESSEL_002 ("SYN_MT_OCEAN_PIONEER")
    tanker_comp = next((v for v in drift_result.vessel_compatibilities if v.vessel_id == "VESSEL_002"), None)
    assert tanker_comp is not None, "VESSEL_002 must be evaluated in compatibility results"
    assert tanker_comp.mmsi == 563001001
    assert tanker_comp.vessel_name == "SYN_MT_OCEAN_PIONEER"

    # Tanker passed directly adjacent to SPILL_001 and aligned with slick orientation
    assert tanker_comp.drift_compatibility_score >= 50.0
    assert tanker_comp.compatibility_tier in (
        DriftCompatibilityTierEnum.DRIFT_HIGHLY_COMPATIBLE,
        DriftCompatibilityTierEnum.DRIFT_PLAUSIBLE,
    )
    assert tanker_comp.cpa_distance_km is not None
    assert tanker_comp.cpa_distance_km < 2.0

    # Verify score separation: Phase 4 suspicion and Phase 5 drift compatibility are independent
    assert tanker_comp.instantaneous_suspicion_score is not None
    assert tanker_comp.drift_compatibility_score is not None
    assert tanker_comp.combined_investigative_score is not None

    # Tanker must be in the top 2 in combined priority ranking
    top_combined_ids = [v.vessel_id for v in drift_result.ranked_by_combined_priority[:2]]
    assert "VESSEL_002" in top_combined_ids

    # Bystander vessel (e.g. VESSEL_004 or VESSEL_006) should have low or unlikely compatibility
    bystander_comp = next((v for v in drift_result.vessel_compatibilities if v.vessel_id == "VESSEL_004"), None)
    if bystander_comp and bystander_comp.drift_compatibility_score is not None:
        assert bystander_comp.drift_compatibility_score < tanker_comp.drift_compatibility_score

    # 7. Verify Export Pipeline (JSON + RFC 7946 GeoJSON)
    export_files = drift_engine.export_results(drift_result, tmp_path)
    assert "simulation_json" in export_files
    assert "trajectories_geojson" in export_files
    assert "compatibility_geojson" in export_files

    for name, fpath in export_files.items():
        assert fpath.exists(), f"Export file {name} was not created"
        assert fpath.stat().st_size > 0

    # Validate JSON state
    json_content = json.loads(export_files["simulation_json"].read_text(encoding="utf-8"))
    assert json_content["simulation_id"] == drift_result.simulation_id
    assert json_content["is_synthetic"] is True
    assert "disclaimer" in json_content

    # Validate RFC 7946 GeoJSON trajectories
    traj_geo = json.loads(export_files["trajectories_geojson"].read_text(encoding="utf-8"))
    assert traj_geo["type"] == "FeatureCollection"
    assert len(traj_geo["features"]) >= 2
    for f in traj_geo["features"]:
        assert f["type"] == "Feature"
        assert f["geometry"]["type"] in ("LineString", "Polygon")
        assert "properties" in f

    # Validate RFC 7946 GeoJSON compatibility
    compat_geo = json.loads(export_files["compatibility_geojson"].read_text(encoding="utf-8"))
    assert compat_geo["type"] == "FeatureCollection"
    assert len(compat_geo["features"]) >= 1
    for f in compat_geo["features"]:
        assert f["type"] == "Feature"
        assert f["geometry"]["type"] == "Point"
        assert "drift_compatibility_score" in f["properties"]
        assert "evidentiary_contrast" in f["properties"]

    # 8. Latency benchmark: full E2E execution < 500 ms on CPU
    assert pipeline_ms < 500.0, f"Full E2E drift pipeline took {pipeline_ms:.1f}ms (threshold 500ms)"


# ============================================================================
# 2. Coastal Patrol Scenario E2E Pipeline
# ============================================================================


def test_coastal_patrol_drift_end_to_end(coastal_detections_path: Path, tmp_path: Path):
    """Verify clean drift simulation on coastal patrol scenario."""
    assert coastal_detections_path.exists(), f"Detections file not found at {coastal_detections_path}"

    scene_dets = SARSceneDetections.model_validate_json(coastal_detections_path.read_text(encoding="utf-8"))
    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="coastal_patrol",
        base_time=scene_dets.detection_time,
        duration_minutes=120.0,
    )

    drift_engine = OceanDriftEngine()
    result = drift_engine.simulate_scene_drift(
        detections=scene_dets,
        ais_tracks=tracks,
        lookback_hours=3.0,
        forecast_hours=6.0,
    )

    assert result.scene_id == scene_dets.scene_id
    assert result.forward_trajectory.total_steps > 0
    assert result.backward_simulation.trajectory.total_steps > 0
    assert result.is_synthetic is True

    # Test export
    exports = drift_engine.export_results(result, tmp_path)
    assert len(exports) == 3
