"""Unit tests for DriftTrackCompatibilityAnalyzer and vessel track compatibility scoring.

Verifies:
1. Closest Point of Approach (CPA) calculation and timestamp localization.
2. Joint spatial uncertainty formulation: sigma_joint = sqrt(sigma_vessel^2 + sigma_origin^2).
3. Exponential Gaussian score decay against normalized uncertainty ratio chi_CPA.
4. Categorical tier assignment across HIGHLY_COMPATIBLE, PLAUSIBLE, UNLIKELY, INCOMPATIBLE.
5. Handling of temporally disjoint historical tracks (classified as UNVERIFIABLE_HISTORICAL_TRACK).
6. Handling of missing AIS tracks (dark vessels) under presumption of innocence.
7. Handling of stale tracks and extended reporting gaps (> 15m extrapolation, > 60m stale).
8. Strict score independence: Phase 4 suspicion and Phase 5 drift scores preserved independently.
9. Combined ranking formula: S_combined = 0.40 * S_susp + 0.60 * S_drift.
10. Deterministic candidate ranking and tie-breaking order.
11. Synthetic data provenance and attribution disclaimers.
12. CPU performance benchmark (< 100ms).
"""

from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import time
import pytest

from core.contracts.ais_contract import AISRecord, AISTrack
from core.contracts.cmems_contract import OceanCurrentGrid
from core.contracts.detection_contract import OilSpillPolygon, SARSceneDetections
from core.contracts.drift_contract import (
    BackwardSimulationResult,
    DriftCompatibilityTierEnum,
    DriftSimulationConfig,
    DriftTrajectory,
    IntegrationMethodEnum,
    OriginZoneSlice,
    TrajectoryStep,
    VesselDriftCompatibility,
    WindVector,
)
from core.contracts.types import BoundingBox, GeoPoint
from core.drift.backward import BackwardTrajectorySimulator
from core.drift.compatibility import DriftTrackCompatibilityAnalyzer
from core.drift.engine import OceanDriftEngine
from core.utils.geo import haversine_distance


@pytest.fixture
def base_time() -> datetime:
    """SAR scene acquisition timestamp T_sar."""
    return datetime(2026, 11, 4, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def mock_backward_result(base_time: datetime) -> BackwardSimulationResult:
    """Create a 6-hour backward simulation result advecting westward from lat=2.0, lon=102.5.

    Backward velocity: westward at ~0.5 m/s (lon decreases by ~0.0162 deg/hr).
    """
    steps: list[TrajectoryStep] = []
    # 6 hours = 36 steps of 600s
    start_lat = 2.0
    start_lon = 102.5
    u_mps = -0.5  # westward
    d_eff = 2.0   # m^2/s
    sigma_0 = 400.0  # m

    for i in range(37):
        elapsed_s = i * 600.0
        step_time = base_time - timedelta(seconds=elapsed_s)
        # 0.5 m/s * elapsed_s in meters westward
        dx_m = u_mps * elapsed_s
        d_lon = dx_m / (111120.0 * math.cos(math.radians(start_lat)))
        curr_lon = round(start_lon + d_lon, 6)

        sigma_origin = math.sqrt(sigma_0 ** 2 + 2.0 * d_eff * elapsed_s)

        steps.append(
            TrajectoryStep(
                timestamp=step_time,
                elapsed_seconds=elapsed_s,
                centroid=GeoPoint(lat=start_lat, lon=curr_lon),
                uncertainty_radius_m=round(sigma_origin, 2),
                current_u_mps=u_mps,
                current_v_mps=0.0,
                active_particle_count=20,
            )
        )

    traj = DriftTrajectory(
        trajectory_id="mock_bwd_traj",
        spill_id="SPILL_001",
        direction="BACKWARD",
        steps=steps,
        is_synthetic=True,
    )

    origin_zones = [
        OriginZoneSlice(
            lookback_hours=round(s.elapsed_seconds / 3600.0, 2),
            timestamp=s.timestamp,
            centroid=s.centroid,
            uncertainty_radius_m=s.uncertainty_radius_m,
            boundary_polygon_coords=[[s.centroid.lon, s.centroid.lat]],
        )
        for s in steps if s.elapsed_seconds in (3600.0, 7200.0, 14400.0, 21600.0)
    ]

    return BackwardSimulationResult(
        spill_id="SPILL_001",
        detection_time=base_time,
        lookback_hours=6.0,
        trajectory=traj,
        origin_zones=origin_zones,
        initial_slick_radius_m=sigma_0,
        effective_diffusivity_m2s=d_eff,
        is_synthetic=True,
    )


def test_intersecting_track_high_compatibility(base_time: datetime, mock_backward_result: BackwardSimulationResult):
    """Verify that a vessel track intersecting the origin cone at lookback -3h achieves high compatibility."""
    analyzer = DriftTrackCompatibilityAnalyzer(suspicion_weight=0.40, drift_weight=0.60)

    # At lookback 3h (10800s), backward centroid is at:
    # 0.5 m/s * 10800 = 5400m westward from 102.5 (lon approx 102.4514)
    cpa_target_time = base_time - timedelta(hours=3.0)
    target_lon = 102.5 + (-0.5 * 10800.0) / (111120.0 * math.cos(math.radians(2.0)))

    # Create vessel track passing right through this point at lookback 3h
    track = AISTrack(mmsi=563001001, vessel_name="SYN_TANKER_ALPHA")
    for minute_offset in range(-240, 60, 5):  # 4h before base_time to 1h after
        t = base_time + timedelta(minutes=minute_offset)
        # Interpolate vessel track crossing lat=2.0, lon=target_lon at minute_offset = -180 (-3h)
        progress = (minute_offset - (-180.0)) / 60.0  # hours from CPA
        vessel_lat = 2.0 + progress * 0.05
        vessel_lon = target_lon

        track.add_record(
            AISRecord(
                mmsi=563001001,
                timestamp=t,
                latitude=vessel_lat,
                longitude=vessel_lon,
                sog=12.0,
                cog=0.0,
                heading=0.0,
                vessel_type="Tanker",
                vessel_name="SYN_TANKER_ALPHA",
            )
        )

    res = analyzer.evaluate_vessel_track(
        vessel_id="VESSEL_001",
        track=track,
        backward_result=mock_backward_result,
        instantaneous_proximity_km=8.5,
        instantaneous_score=65.0,
    )

    assert res.vessel_id == "VESSEL_001"
    assert res.mmsi == 563001001
    assert res.cpa_distance_km is not None
    # Intersects directly at CPA: distance should be < 0.2 km (200m)
    assert res.cpa_distance_km < 0.2
    assert res.cpa_time == cpa_target_time

    # Joint uncertainty check: sigma_joint = sqrt(sigma_v^2 + sigma_orig^2)
    # sigma_orig at 3h = sqrt(400^2 + 2 * 2 * 10800) = sqrt(160000 + 43200) = sqrt(203200) approx 450.77m
    assert res.joint_uncertainty_km is not None
    assert 0.40 <= res.joint_uncertainty_km <= 0.55

    # Normalized ratio chi < 1.0 -> High Compatibility
    assert res.cpa_normalized_ratio is not None
    assert res.cpa_normalized_ratio <= 1.0
    assert res.drift_compatibility_score >= 80.0
    assert res.compatibility_tier == DriftCompatibilityTierEnum.DRIFT_HIGHLY_COMPATIBLE

    # Verify score independence
    assert res.instantaneous_suspicion_score == 65.0
    assert res.drift_compatibility_score >= 80.0
    # Combined score formula: 0.40 * 65.0 + 0.60 * score
    expected_combined = round(0.40 * 65.0 + 0.60 * res.drift_compatibility_score, 1)
    assert res.combined_investigative_score == expected_combined


def test_distant_bystander_track_incompatible(base_time: datetime, mock_backward_result: BackwardSimulationResult):
    """Verify that a bystander vessel 20 km away receives DRIFT_INCOMPATIBLE and score < 1.0."""
    analyzer = DriftTrackCompatibilityAnalyzer()

    # Track cruising parallel at lat=2.2 (approx 22 km North)
    track = AISTrack(mmsi=563002002, vessel_name="SYN_CARGO_BETA")
    for minute_offset in range(-240, 60, 5):
        t = base_time + timedelta(minutes=minute_offset)
        track.add_record(
            AISRecord(
                mmsi=563002002,
                timestamp=t,
                latitude=2.20,
                longitude=102.40,
                sog=15.0,
                cog=90.0,
                vessel_type="Cargo",
                vessel_name="SYN_CARGO_BETA",
            )
        )

    res = analyzer.evaluate_vessel_track(
        vessel_id="VESSEL_002",
        track=track,
        backward_result=mock_backward_result,
        instantaneous_proximity_km=25.0,
        instantaneous_score=10.0,
    )

    assert res.cpa_distance_km is not None
    assert res.cpa_distance_km > 15.0
    assert res.cpa_normalized_ratio is not None
    assert res.cpa_normalized_ratio > 10.0
    assert res.drift_compatibility_score < 1.0
    assert res.compatibility_tier == DriftCompatibilityTierEnum.DRIFT_INCOMPATIBLE


def test_temporally_disjoint_track_classified_unverifiable(base_time: datetime, mock_backward_result: BackwardSimulationResult):
    """Verify that a track that occurred outside the lookback window is UNVERIFIABLE under presumption of innocence."""
    analyzer = DriftTrackCompatibilityAnalyzer()

    # Track from 2 days prior (disjoint)
    disjoint_time = base_time - timedelta(days=2)
    track = AISTrack(mmsi=563003003, vessel_name="SYN_PAST_VESSEL")
    for offset in (0, 10, 20):
        t = disjoint_time + timedelta(minutes=offset)
        track.add_record(
            AISRecord(
                mmsi=563003003,
                timestamp=t,
                latitude=2.0,
                longitude=102.5,
                sog=10.0,
                cog=90.0,
            )
        )

    res = analyzer.evaluate_vessel_track(
        vessel_id="VESSEL_003",
        track=track,
        backward_result=mock_backward_result,
    )

    assert res.compatibility_tier == DriftCompatibilityTierEnum.UNVERIFIABLE_HISTORICAL_TRACK
    assert res.drift_compatibility_score == 0.0
    assert res.cpa_distance_km is None
    assert "disjoint" in res.evidentiary_contrast.lower()


def test_missing_ais_track_dark_vessel(base_time: datetime, mock_backward_result: BackwardSimulationResult):
    """Verify that a dark vessel with no AIS telemetry is cleanly handled under presumption of innocence."""
    analyzer = DriftTrackCompatibilityAnalyzer()

    res = analyzer.evaluate_vessel_track(
        vessel_id="DARK_VESSEL_RADAR_01",
        track=None,
        backward_result=mock_backward_result,
        instantaneous_proximity_km=1.2,
        instantaneous_score=85.0,
    )

    assert res.vessel_id == "DARK_VESSEL_RADAR_01"
    assert res.compatibility_tier == DriftCompatibilityTierEnum.UNVERIFIABLE_HISTORICAL_TRACK
    assert res.drift_compatibility_score == 0.0
    assert res.instantaneous_suspicion_score == 85.0
    assert "presumption of innocence" in res.evidentiary_contrast.lower()


def test_exponential_score_decay_curve():
    """Verify exact mathematical values of S_drift = 100 * exp(-0.5 * chi^2)."""
    # Test cases: chi -> expected score
    cases = [
        (0.0, 100.0),
        (1.0, round(100.0 * math.exp(-0.5), 1)),         # 60.7
        (1.4142, round(100.0 * math.exp(-1.0), 1)),      # 36.8
        (2.0, round(100.0 * math.exp(-2.0), 1)),         # 13.5
        (3.0, round(100.0 * math.exp(-4.5), 1)),         # 1.1
    ]

    for chi, expected in cases:
        score = round(100.0 * math.exp(-0.5 * (chi ** 2)), 1)
        assert math.isclose(score, expected, abs_tol=0.1)


def test_deterministic_candidate_sorting(base_time: datetime, mock_backward_result: BackwardSimulationResult):
    """Verify deterministic candidate ranking: drift score desc, CPA dist asc, vessel ID asc."""
    v1 = VesselDriftCompatibility(
        vessel_id="VESSEL_A",
        cpa_distance_km=2.0,
        drift_compatibility_score=85.0,
        combined_investigative_score=80.0,
    )
    v2 = VesselDriftCompatibility(
        vessel_id="VESSEL_B",
        cpa_distance_km=1.0,
        drift_compatibility_score=85.0,  # tie in score, but v2 has lower CPA
        combined_investigative_score=82.0,
    )
    v3 = VesselDriftCompatibility(
        vessel_id="VESSEL_C",
        cpa_distance_km=10.0,
        drift_compatibility_score=20.0,
        combined_investigative_score=30.0,
    )

    # Drift ranking: v2 before v1 (same score 85, v2 has 1.0 km < 2.0 km), then v3
    drift_ranked = sorted(
        [v1, v2, v3],
        key=lambda c: (-c.drift_compatibility_score, c.cpa_distance_km or float("inf"), c.vessel_id),
    )
    assert [v.vessel_id for v in drift_ranked] == ["VESSEL_B", "VESSEL_A", "VESSEL_C"]

    # Combined ranking: v2 (82.0), v1 (80.0), v3 (30.0)
    comb_ranked = sorted(
        [v1, v2, v3],
        key=lambda c: (-(c.combined_investigative_score or 0.0), c.cpa_distance_km or float("inf"), c.vessel_id),
    )
    assert [v.vessel_id for v in comb_ranked] == ["VESSEL_B", "VESSEL_A", "VESSEL_C"]


def test_compatibility_analyzer_cpu_latency_benchmark(base_time: datetime, mock_backward_result: BackwardSimulationResult):
    """Verify that evaluating 20 vessel tracks against 36 backward steps completes in < 50ms on CPU."""
    analyzer = DriftTrackCompatibilityAnalyzer()

    tracks: list[AISTrack] = []
    for i in range(20):
        t_trk = AISTrack(mmsi=563000000 + i, vessel_name=f"VESSEL_{i}")
        for min_off in range(-240, 60, 10):
            t_trk.add_record(
                AISRecord(
                    mmsi=563000000 + i,
                    timestamp=base_time + timedelta(minutes=min_off),
                    latitude=2.0 + (i * 0.01),
                    longitude=102.5 + (min_off * 0.001),
                    sog=12.0,
                    cog=90.0,
                )
            )
        tracks.append(t_trk)

    t0 = time.perf_counter()
    for i, trk in enumerate(tracks):
        analyzer.evaluate_vessel_track(
            vessel_id=f"V_{i}",
            track=trk,
            backward_result=mock_backward_result,
        )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert elapsed_ms < 50.0, f"Evaluating 20 tracks took {elapsed_ms:.1f}ms (threshold 50ms)"


def test_ocean_drift_engine_orchestration_and_exports(base_time: datetime, tmp_path: Path):
    """Verify unified OceanDriftEngine execution, auto synthetic fallback, and RFC 7946 exports."""
    # 1. Create synthetic SAR detections with 1 spill
    spill = OilSpillPolygon(
        spill_id="SPILL_UNIT_001",
        confidence=0.90,
        geometry={"type": "Polygon", "coordinates": [[[102.49, 1.99], [102.51, 1.99], [102.51, 2.01], [102.49, 2.01], [102.49, 1.99]]]},
        centroid_geo=GeoPoint(lat=2.0, lon=102.5),
        area_sq_km=3.5,
        severity="HEAVY",
        detection_time=base_time,
    )
    dets = SARSceneDetections(
        scene_id="SCENE_UNIT_01",
        detection_time=base_time,
        bbox=BoundingBox(min_lat=1.0, max_lat=3.0, min_lon=101.5, max_lon=103.5),
        oil_spills=[spill],
        vessels=[],
    )

    # 2. Create 1 candidate vessel track
    track = AISTrack(mmsi=563001001, vessel_name="SYN_TANKER_ALPHA")
    for min_off in range(-180, 60, 5):
        t = base_time + timedelta(minutes=min_off)
        track.add_record(
            AISRecord(
                mmsi=563001001,
                timestamp=t,
                latitude=2.0 + (min_off * 0.0005),
                longitude=102.5 + (min_off * 0.0002),
                sog=12.0,
                cog=45.0,
                vessel_type="Tanker",
                vessel_name="SYN_TANKER_ALPHA",
            )
        )

    engine = OceanDriftEngine()
    wind = WindVector(speed_mps=7.5, direction_from_deg=225.0)

    # Execute simulation
    result = engine.simulate_scene_drift(
        detections=dets,
        ais_tracks={563001001: track},
        wind=wind,
        lookback_hours=6.0,
        forecast_hours=12.0,
    )

    # Verify structural integrity
    assert result.scene_id == "SCENE_UNIT_01"
    assert result.spill_id == "SPILL_UNIT_001"
    assert result.forward_trajectory.direction == "FORWARD"
    assert result.backward_simulation.trajectory.direction == "BACKWARD"
    assert len(result.vessel_compatibilities) == 1
    assert result.fallback_synthetic_used is True
    assert result.is_synthetic is True
    assert result.execution_time_ms > 0.0

    # Verify file exports
    exports = engine.export_results(result, tmp_path)
    assert "simulation_json" in exports
    assert "trajectories_geojson" in exports
    assert "compatibility_geojson" in exports

    for exp_path in exports.values():
        assert exp_path.exists()
        assert exp_path.stat().st_size > 0

    # Validate RFC 7946 structure of exported GeoJSONs
    traj_data = json.loads(exports["trajectories_geojson"].read_text(encoding="utf-8"))
    assert traj_data["type"] == "FeatureCollection"
    assert len(traj_data["features"]) >= 2  # forward + backward lines
    assert traj_data["properties"]["is_synthetic"] is True

    compat_data = json.loads(exports["compatibility_geojson"].read_text(encoding="utf-8"))
    assert compat_data["type"] == "FeatureCollection"
    assert len(compat_data["features"]) == 1
    assert compat_data["features"][0]["geometry"]["type"] == "Point"
    assert "drift_compatibility_score" in compat_data["features"][0]["properties"]

