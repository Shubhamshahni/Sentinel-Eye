"""End-to-end integration tests for Phase 4 AIS Correlation & Polluter Prioritization Pipeline.

Validates:
1. End-to-end correlation and multi-factor scoring on canonical 'strait_of_malacca_spill' scenario.
2. End-to-end correlation on canonical 'coastal_patrol' scenario.
3. Real disjoint dataset defense: temporal mismatch gate blocks false attribution.
4. Presumption of innocence guardrails on low-confidence radar returns (< 0.55).
5. RFC 7946 GeoJSON and JSON export pipeline validation for Phase 6 backend and Phase 7 UI.
6. Execution latency benchmark (NFR-1: < 150ms on CPU).
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import time
import pytest

from core.ais.engine import AISCorrelationEngine
from core.ais.synthetic import SyntheticAISFixtureGenerator
from core.contracts.correlation_contract import (
    AISCorrelationResult,
    CoverageEvidenceStatusEnum,
    InvestigativePriorityEnum,
    VesselClassificationEnum,
)
from core.contracts.detection_contract import SARSceneDetections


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


@pytest.fixture(scope="session")
def sample_ais_csv_path(project_root: Path) -> Path:
    """Return path to sample AIS CSV file."""
    return project_root / "data" / "sample" / "ais" / "sample_ais.csv"


# ============================================================================
# 1. Strait of Malacca Scenario E2E Pipeline
# ============================================================================


def test_malacca_scenario_end_to_end(malacca_detections_path: Path, tmp_path: Path):
    """Verify end-to-end correlation, ranking, and export on Strait of Malacca scenario."""
    assert malacca_detections_path.exists(), f"Detections file not found at {malacca_detections_path}"

    # 1. Load SAR Detections
    scene_dets = SARSceneDetections.model_validate_json(malacca_detections_path.read_text(encoding="utf-8"))
    assert scene_dets.total_vessels == 6
    assert scene_dets.total_spills == 2

    # 2. Generate synchronized synthetic AIS tracks
    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="strait_of_malacca_spill",
        base_time=scene_dets.detection_time,
        duration_minutes=60.0,
        include_silent_gap=False,
    )
    assert len(tracks) >= 5

    # 3. Execute End-to-End Correlation
    engine = AISCorrelationEngine()
    result = engine.correlate_scene(
        detections=scene_dets,
        ais_source=tracks,
        coverage_status=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
    )

    # 4. Verify Association & Classification Metrics
    assert result.total_sar_vessels == 6
    assert result.cooperative_count == 5
    assert result.potential_dark_count == 1
    assert result.unmatched_ais_count == 0  # Bystander transiting outside scene extent is excluded from scene ghosts
    assert result.attribution_permitted is True

    # 5. Verify Candidate Priority Ranking
    assert len(result.priority_ranked_vessels) == 6
    top_candidate = result.priority_ranked_vessels[0]

    # VLCC Tanker VESSEL_002 ("SYN_MT_OCEAN_PIONEER") must be ranked #1
    assert top_candidate.vessel_id == "VESSEL_002"
    assert top_candidate.mmsi == 563001001
    assert top_candidate.vessel_name == "SYN_MT_OCEAN_PIONEER"
    assert top_candidate.classification == VesselClassificationEnum.COOPERATIVE_VESSEL
    assert top_candidate.priority.vessel_capability_classification == "TANKER"
    assert top_candidate.priority.total_score >= 75.0
    assert top_candidate.priority.priority_level == InvestigativePriorityEnum.HIGH_PRIORITY
    assert top_candidate.priority.proximity_score == 40.0  # Distance < 0.5km
    assert top_candidate.priority.alignment_score == 25.0  # Aligned <= 30°

    # Potential Dark Vessel VESSEL_001 (small craft, ~1.16km from spill)
    dark_vessel = result.get_candidate_by_vessel_id("VESSEL_001")
    assert dark_vessel is not None
    assert dark_vessel.mmsi is None
    assert dark_vessel.classification == VesselClassificationEnum.POTENTIAL_DARK_VESSEL
    assert dark_vessel.priority.transponder_status_score == 15.0  # Potential dark vessel
    assert dark_vessel.priority.total_score >= 50.0  # Elevated investigative priority

    # Verify Look-Alike Spill Dampening on Candidate near SPILL_002
    vessels_near_look_alike = [v for v in result.correlated_vessels if v.nearest_spill_id == "SPILL_002"]
    if vessels_near_look_alike:
        assert all(v.priority.is_look_alike_dampened for v in vessels_near_look_alike)

    # 6. Verify Mandatory Safeguard Disclaimers
    assert "PRELIMINARY INVESTIGATIVE PRIORITY" in result.investigative_disclaimer
    assert "Phase 5 Lagrangian hydrodynamic drift" in result.investigative_disclaimer

    # 7. Verify JSON and GeoJSON Serialization
    export_files = engine.save_correlation_result(result, output_dir=tmp_path)
    assert export_files["correlation_json"].exists()
    assert export_files["correlated_vessels_geojson"].exists()
    assert export_files["dark_vessels_geojson"].exists()

    # Validate correlation.json schema
    corr_raw = json.loads(export_files["correlation_json"].read_text(encoding="utf-8"))
    assert corr_raw["scene_id"] == scene_dets.scene_id
    assert len(corr_raw["correlated_vessels"]) == 6
    assert len(corr_raw["priority_ranked_vessels"]) == 6

    # Validate correlated_vessels.geojson RFC 7946 compliance
    vessels_geo = json.loads(export_files["correlated_vessels_geojson"].read_text(encoding="utf-8"))
    assert vessels_geo["type"] == "FeatureCollection"
    assert len(vessels_geo["features"]) == 6
    feature_props = [f["properties"] for f in vessels_geo["features"]]
    assert all("priority_score" in p for p in feature_props)
    assert all("priority_level" in p for p in feature_props)
    assert all("feature_type" in p and p["feature_type"] == "correlated_vessel" for p in feature_props)

    # Validate dark_vessels.geojson
    dark_geo = json.loads(export_files["dark_vessels_geojson"].read_text(encoding="utf-8"))
    assert dark_geo["type"] == "FeatureCollection"
    assert len(dark_geo["features"]) == 1
    assert dark_geo["features"][0]["properties"]["sar_detection_id"] == "VESSEL_001"


# ============================================================================
# 2. Coastal Patrol Scenario E2E Pipeline
# ============================================================================


def test_coastal_patrol_scenario_end_to_end(coastal_detections_path: Path, tmp_path: Path):
    """Verify end-to-end correlation and ranking on Coastal Patrol scenario."""
    assert coastal_detections_path.exists(), f"Detections file not found at {coastal_detections_path}"

    scene_dets = SARSceneDetections.model_validate_json(coastal_detections_path.read_text(encoding="utf-8"))

    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="coastal_patrol",
        base_time=scene_dets.detection_time,
        duration_minutes=60.0,
    )

    engine = AISCorrelationEngine()
    result = engine.correlate_scene(
        detections=scene_dets,
        ais_source=tracks,
        coverage_status=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
    )

    assert result.total_sar_vessels == scene_dets.total_vessels
    assert result.attribution_permitted is True
    assert len(result.priority_ranked_vessels) == scene_dets.total_vessels

    # Export and verify files
    export_files = engine.save_correlation_result(result, output_dir=tmp_path)
    assert export_files["correlation_json"].exists()
    assert export_files["correlated_vessels_geojson"].exists()
    assert export_files["dark_vessels_geojson"].exists()


# ============================================================================
# 3. Real Disjoint Data Defense
# ============================================================================


def test_real_disjoint_temporal_defense_rejection(malacca_detections_path: Path, sample_ais_csv_path: Path):
    """Verify temporal mismatch defense halts attribution and produces zero false accusations."""
    scene_dets = SARSceneDetections.model_validate_json(malacca_detections_path.read_text(encoding="utf-8"))

    # sample_ais.csv is from 2026-11-03T06:00:00Z, while scene is 2026-11-03T17:32:27Z (~11.5 hours disjoint)
    engine = AISCorrelationEngine()
    result = engine.correlate_scene(
        detections=scene_dets,
        ais_source=sample_ais_csv_path,
        enforce_temporal_gate=True,
    )

    # Attribution must be aborted
    assert result.attribution_permitted is False
    assert result.cooperative_count == 0
    assert result.potential_dark_count == 0
    assert result.suspected_dark_count == 0
    assert len(result.correlated_vessels) == 0
    assert result.temporal_mismatch_report is not None
    assert result.temporal_mismatch_report.attribution_permitted is False
    assert "TEMPORAL MISMATCH GUARDRAIL TRIGGERED" in result.disclaimer


def test_synthetic_disjoint_dataset_defense(malacca_detections_path: Path):
    """Verify temporal mismatch gate on a 600+ day historical dataset."""
    scene_dets = SARSceneDetections.model_validate_json(malacca_detections_path.read_text(encoding="utf-8"))

    # 614.5 days offset dataset
    disjoint_records = SyntheticAISFixtureGenerator.generate_temporally_mismatched_dataset(
        scenario_name="strait_of_malacca_spill",
        base_time=scene_dets.detection_time,
        offset_days=614.5,
    )

    engine = AISCorrelationEngine()
    result = engine.correlate_scene(
        detections=scene_dets,
        ais_source=disjoint_records,
        enforce_temporal_gate=True,
    )

    assert result.attribution_permitted is False
    assert result.cooperative_count == 0
    assert result.temporal_mismatch_report is not None
    assert result.temporal_mismatch_report.temporal_gap_days is not None
    assert result.temporal_mismatch_report.temporal_gap_days > 600.0


# ============================================================================
# 4. Latency Benchmark (NFR-1)
# ============================================================================


def test_end_to_end_correlation_latency_benchmark(malacca_detections_path: Path):
    """Verify complete end-to-end correlation and ranking executes in < 150ms on CPU."""
    scene_dets = SARSceneDetections.model_validate_json(malacca_detections_path.read_text(encoding="utf-8"))
    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="strait_of_malacca_spill",
        base_time=scene_dets.detection_time,
    )

    engine = AISCorrelationEngine()

    # Warmup pass
    engine.correlate_scene(detections=scene_dets, ais_source=tracks)

    # Measure best of 3 passes to avoid OS GC jitter
    latencies = []
    for _ in range(3):
        t0 = time.perf_counter()
        res = engine.correlate_scene(detections=scene_dets, ais_source=tracks)
        latencies.append((time.perf_counter() - t0) * 1000.0)

    best_ms = min(latencies)
    assert best_ms < 150.0, f"End-to-end correlation latency {best_ms:.2f}ms exceeded 150ms budget"


# ============================================================================
# 5. Safeguards & Presumption of Innocence Integration Tests
# ============================================================================


def test_low_confidence_radar_guardrail_integration(malacca_detections_path: Path):
    """Verify low-confidence radar detection (< 0.55) receives INSUFFICIENT_EVIDENCE in E2E pipeline."""
    scene_dets = SARSceneDetections.model_validate_json(malacca_detections_path.read_text(encoding="utf-8"))

    # Synthesize a low-confidence detection right beside the spill
    from core.contracts.detection_contract import VesselDetection
    from core.contracts.types import GeoPoint

    low_conf_vessel = VesselDetection(
        detection_id="VESSEL_LOW_CONF",
        confidence=0.52,  # < 0.55 threshold
        bbox=(110.0, 110.0, 120.0, 120.0),
        location=GeoPoint(lat=1.2586, lon=103.8450),  # Right at the spill centroid!
        estimated_length_m=280.0,  # Tanker-sized
        estimated_heading_deg=35.3,  # Perfectly aligned
        is_simulated_ground_truth=True,
    )
    modified_vessels = list(scene_dets.vessels) + [low_conf_vessel]
    test_scene = SARSceneDetections(
        scene_id="TEST_LOW_CONF_SCENE",
        detection_time=scene_dets.detection_time,
        vessels=modified_vessels,
        oil_spills=scene_dets.oil_spills,
        total_vessels=len(modified_vessels),
        total_spills=scene_dets.total_spills,
        is_simulated_ground_truth=True,
    )

    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="strait_of_malacca_spill",
        base_time=scene_dets.detection_time,
        include_silent_gap=False,
    )

    engine = AISCorrelationEngine()
    result = engine.correlate_scene(detections=test_scene, ais_source=tracks)

    low_conf_candidate = result.get_candidate_by_vessel_id("VESSEL_LOW_CONF")
    assert low_conf_candidate is not None
    # Despite 0 distance and 280m length, low radar confidence MUST override priority
    assert low_conf_candidate.priority.priority_level == InvestigativePriorityEnum.INSUFFICIENT_EVIDENCE
    assert any("EVIDENCE_GUARDRAIL" in f for f in low_conf_candidate.priority.reasoning_factors)

    assert result.execution_time_ms < 150.0
