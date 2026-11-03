r"""Unit tests for BackwardTrajectorySimulator and source origin reconstruction.

Verifies:
1. Deterministic reverse-time advection and timestamp progression (T_sar -> T_sar - dt).
2. Reverse-time coordinate direction correctness.
3. Numerical loop closure (forward 12h + backward 12h) in a stationary deterministic field (< 20m error).
   Note: strictly an implementation consistency check; does not validate real oceanographic accuracy.
4. Monotonically expanding origin uncertainty cone (sigma_origin(t) = sqrt(sigma_0^2 + 2 * D_eff * t)).
5. Phase 3 OilSpillPolygon contract ingestion and equivalent radius scaling.
6. Multi-particle deterministic source-origin trajectory ensemble.
7. Discrete lookback snapshots with boundary polygons and POSSIBLE_SOURCE_ORIGIN_REGION labeling.
8. Missing and disjoint environmental data fallback with explicit synthetic flagging.
9. Synthetic data provenance and oceanographic limitation disclaimers.
10. CPU latency benchmark (NFR-1: < 150ms).
"""

from datetime import datetime, timezone
import math
import time
import pytest
import numpy as np

from core.contracts.cmems_contract import OceanCurrentGrid
from core.contracts.detection_contract import OilSpillPolygon, OilSpillSeverityEnum
from core.contracts.drift_contract import (
    DriftSimulationConfig,
    IntegrationMethodEnum,
)
from core.contracts.types import BoundingBox, GeoPoint
from core.drift.backward import BackwardTrajectorySimulator
from core.drift.environment import EnvironmentalFieldProvider
from core.utils.geo import haversine_distance


@pytest.fixture
def stationary_eddy_grid() -> OceanCurrentGrid:
    """Create a stationary rotating eddy current grid centered at lat=2.0, lon=102.0."""
    bbox = BoundingBox(min_lat=0.0, max_lat=4.0, min_lon=100.0, max_lon=104.0)
    lats = list(np.linspace(0.0, 4.0, 41))
    lons = list(np.linspace(100.0, 104.0, 41))

    center_lat = 2.0
    center_lon = 102.0
    omega = 0.00003  # rad/s (realistic ocean mesoscale eddy)
    mean_u = 0.3
    mean_v = -0.1

    u_mat = []
    v_mat = []
    for lat in lats:
        u_row = []
        v_row = []
        y_m = (lat - center_lat) * 111120.0
        for lon in lons:
            x_m = (lon - center_lon) * 111120.0 * math.cos(math.radians(center_lat))
            u_row.append(round(float(mean_u - omega * y_m), 4))
            v_row.append(round(float(mean_v + omega * x_m), 4))
        u_mat.append(u_row)
        v_mat.append(v_row)

    return OceanCurrentGrid(
        dataset_id="test_stationary_eddy",
        timestamp=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        bbox=bbox,
        latitudes=[round(float(x), 4) for x in lats],
        longitudes=[round(float(x), 4) for x in lons],
        u_velocity=u_mat,
        v_velocity=v_mat,
    )


@pytest.fixture
def uniform_eastward_grid() -> OceanCurrentGrid:
    """Create a uniform eastward 0.5 m/s current grid."""
    bbox = BoundingBox(min_lat=0.0, max_lat=5.0, min_lon=100.0, max_lon=105.0)
    lats = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    lons = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0]

    u_mat = [[0.5 for _ in lons] for _ in lats]
    v_mat = [[0.0 for _ in lons] for _ in lats]

    return OceanCurrentGrid(
        dataset_id="test_uniform_eastward",
        timestamp=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        bbox=bbox,
        latitudes=lats,
        longitudes=lons,
        u_velocity=u_mat,
        v_velocity=v_mat,
    )


def test_reverse_time_coordinate_direction(uniform_eastward_grid: OceanCurrentGrid):
    """Verify that in eastward flow, backward advection moves westward (longitude decreases)."""
    env = EnvironmentalFieldProvider(grid=uniform_eastward_grid)
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc),
        duration_hours=2.0,
        timestep_seconds=600,
        integration_method=IntegrationMethodEnum.RK2,
    )
    sim = BackwardTrajectorySimulator(env=env, config=config)

    origin = GeoPoint(lat=2.0, lon=102.0)
    res = sim.simulate_backward(spill=origin, lookback_hours=2.0, initial_radius_m=0.0)

    # Initial step should be at detection time
    assert res.trajectory.steps[0].centroid.lon == 102.0
    # Final backward step should have advected westward (lon < 102.0)
    final_step = res.trajectory.steps[-1]
    assert final_step.centroid.lon < 102.0
    # 2 hours at 0.5 m/s = 3600 meters westward
    dist_m = haversine_distance(origin, final_step.centroid, unit="m")
    assert math.isclose(dist_m, 3600.0, abs_tol=10.0)


def test_stationary_field_numerical_loop_closure(stationary_eddy_grid: OceanCurrentGrid):
    """Verify numerical reversibility in a stationary deterministic velocity field.

    SCIENTIFIC NOTE: This test checks numerical implementation consistency and algorithm
    reversibility using Runge-Kutta 2nd Order integration with diffusion disabled.
    It does NOT validate real oceanographic accuracy, as real ocean currents are time-dependent,
    chaotic, and dissipative.
    """
    env = EnvironmentalFieldProvider(grid=stationary_eddy_grid)
    dt = 600  # 10 minutes
    sim_hours = 12.0

    # 1. Forward simulation from P0
    p0 = GeoPoint(lat=2.2, lon=102.0)  # offset from vortex center
    fwd_config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        duration_hours=sim_hours,
        timestep_seconds=dt,
        integration_method=IntegrationMethodEnum.RK2,
        enable_diffusion=False,
        particle_count=1,
    )
    from core.drift.advection import LagrangianAdvectionEngine
    fwd_engine = LagrangianAdvectionEngine(env=env, config=fwd_config)
    fwd_traj = fwd_engine.simulate_forward(origin=p0, initial_uncertainty_radius_m=0.0)
    p_term = fwd_traj.final_location
    assert p_term is not None

    # Verify particle moved significantly during 12 hours
    assert haversine_distance(p0, p_term, unit="m") > 1000.0

    # 2. Backward simulation from P_term
    bwd_config = DriftSimulationConfig(
        start_time=fwd_traj.steps[-1].timestamp,
        duration_hours=sim_hours,
        timestep_seconds=dt,
        integration_method=IntegrationMethodEnum.RK2,
        enable_diffusion=False,
        particle_count=1,
    )
    bwd_sim = BackwardTrajectorySimulator(env=env, config=bwd_config)
    bwd_res = bwd_sim.simulate_backward(
        spill=p_term,
        detection_time=fwd_traj.steps[-1].timestamp,
        lookback_hours=sim_hours,
        initial_radius_m=0.0,
    )
    p_rec = bwd_res.trajectory.final_location
    assert p_rec is not None

    # Loop closure error: distance between original p0 and reconstructed p_rec
    closure_error_m = haversine_distance(p0, p_rec, unit="m")

    # Pass target: closure error < 20.0 meters over 12 hours (72 numerical steps)
    assert closure_error_m < 20.0, f"Numerical closure error was {closure_error_m:.2f}m (threshold 20m)"


def test_monotonically_expanding_origin_uncertainty(uniform_eastward_grid: OceanCurrentGrid):
    """Verify that backward origin uncertainty expands monotonically with lookback time.

    sigma_origin(t) = sqrt(sigma_0^2 + 2 * D_eff * t)
    """
    env = EnvironmentalFieldProvider(grid=uniform_eastward_grid)
    d_eff = 3.0  # m^2/s
    sigma_0 = 400.0  # m
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc),
        duration_hours=24.0,
        timestep_seconds=600,
        horizontal_diffusivity_m2s=d_eff,
        particle_count=1,
    )
    sim = BackwardTrajectorySimulator(env=env, config=config)

    origin = GeoPoint(lat=2.0, lon=102.0)
    res = sim.simulate_backward(spill=origin, lookback_hours=24.0, initial_radius_m=sigma_0)

    steps = res.trajectory.steps
    assert len(steps) > 1

    # Verify monotonic expansion
    for i in range(len(steps) - 1):
        assert steps[i + 1].uncertainty_radius_m >= steps[i].uncertainty_radius_m

    # Check exact mathematical value at 12 hours (43200 s)
    step_12h = min(steps, key=lambda s: abs(s.elapsed_seconds - 43200.0))
    expected_12h = math.sqrt(sigma_0 ** 2 + 2.0 * d_eff * 43200.0)
    assert math.isclose(step_12h.uncertainty_radius_m, expected_12h, abs_tol=1.0)


def test_oil_spill_polygon_contract_ingestion(uniform_eastward_grid: OceanCurrentGrid):
    """Verify direct ingestion of Phase 3 OilSpillPolygon and automatic equivalent radius scaling."""
    env = EnvironmentalFieldProvider(grid=uniform_eastward_grid)
    sim = BackwardTrajectorySimulator(env=env)

    t_sar = datetime(2026, 11, 4, 8, 30, tzinfo=timezone.utc)
    spill = OilSpillPolygon(
        spill_id="SPILL_SAR_MALACCA_001",
        confidence=0.92,
        centroid_geo=GeoPoint(lat=2.1, lon=102.2),
        geometry={
            "type": "Polygon",
            "coordinates": [[[102.19, 2.09], [102.21, 2.09], [102.21, 2.11], [102.19, 2.11], [102.19, 2.09]]],
        },
        area_sq_km=4.0,
        severity="HEAVY",
        detection_time=t_sar,
    )

    res = sim.simulate_backward(spill=spill, lookback_hours=6.0)

    assert res.spill_id == "SPILL_SAR_MALACCA_001"
    assert res.trajectory.steps[0].centroid.lat == 2.1
    assert res.trajectory.steps[0].centroid.lon == 102.2

    # Expected equivalent radius: sqrt(4.0 * 1e6 / pi) approx 1128.38 m
    expected_sigma_0 = math.sqrt(4.0 * 1e6 / math.pi)
    assert math.isclose(res.initial_slick_radius_m, expected_sigma_0, abs_tol=2.0)


def test_multi_particle_backward_ensemble(uniform_eastward_grid: OceanCurrentGrid):
    """Verify that multiple deterministic backward particles advect without diffusion."""
    env = EnvironmentalFieldProvider(grid=uniform_eastward_grid)
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc),
        duration_hours=6.0,
        timestep_seconds=600,
        particle_count=20,
    )
    sim = BackwardTrajectorySimulator(env=env, config=config)

    origin = GeoPoint(lat=2.0, lon=102.0)
    res = sim.simulate_backward(spill=origin, lookback_hours=6.0, initial_radius_m=300.0)

    assert res.trajectory.steps[0].active_particle_count == 20
    assert res.trajectory.steps[-1].active_particle_count == 20
    assert res.trajectory.steps[-1].centroid.lon < 102.0


def test_discrete_lookback_snapshots_and_labels(uniform_eastward_grid: OceanCurrentGrid):
    """Verify origin snapshots generated at discrete intervals carry POSSIBLE_SOURCE_ORIGIN_REGION."""
    env = EnvironmentalFieldProvider(grid=uniform_eastward_grid)
    sim = BackwardTrajectorySimulator(env=env)

    origin = GeoPoint(lat=2.0, lon=102.0)
    snapshots = [1.0, 3.0, 6.0, 12.0]
    res = sim.simulate_backward(
        spill=origin,
        lookback_hours=12.0,
        lookback_snapshots=snapshots,
    )

    assert len(res.origin_zones) == 4
    for zone in res.origin_zones:
        assert zone.label == "POSSIBLE_SOURCE_ORIGIN_REGION"
        assert zone.boundary_polygon_coords is not None
        assert len(zone.boundary_polygon_coords) >= 16
        # Closed ring check
        assert zone.boundary_polygon_coords[0] == zone.boundary_polygon_coords[-1]

    # Test lookup helper
    zone_3h = res.get_origin_at_lookback(3.0)
    assert zone_3h is not None
    assert math.isclose(zone_3h.lookback_hours, 3.0, abs_tol=0.2)


def test_disjoint_environmental_data_synthetic_fallback(uniform_eastward_grid: OceanCurrentGrid):
    """Verify automatic synthetic grid fallback when spill centroid is outside CMEMS bounding box."""
    env = EnvironmentalFieldProvider(grid=uniform_eastward_grid)  # bbox lat: 0..5, lon: 100..105
    sim = BackwardTrajectorySimulator(env=env)

    # Distant point far outside grid: lat=20.0, lon=120.0
    distant_spill = GeoPoint(lat=20.0, lon=120.0)
    res = sim.simulate_backward(spill=distant_spill, lookback_hours=6.0)

    # Must cleanly complete using synthetic fallback
    assert res.fallback_synthetic_used is True
    assert res.data_source == "SYNTHETIC_OFFLINE_FALLBACK"
    assert res.is_synthetic is True
    assert res.trajectory.total_steps > 0
    assert res.trajectory.steps[0].centroid.lat == 20.0


def test_geojson_feature_collection_export(uniform_eastward_grid: OceanCurrentGrid):
    """Verify to_geojson_feature_collection produces valid RFC 7946 GeoJSON."""
    env = EnvironmentalFieldProvider(grid=uniform_eastward_grid)
    sim = BackwardTrajectorySimulator(env=env)

    origin = GeoPoint(lat=2.0, lon=102.0)
    res = sim.simulate_backward(
        spill=origin,
        lookback_hours=6.0,
        lookback_snapshots=[2.0, 4.0, 6.0],
    )

    geojson = res.to_geojson_feature_collection()
    assert geojson["type"] == "FeatureCollection"
    # 1 trajectory LineString + 3 Polygon origin zones = 4 features
    assert len(geojson["features"]) == 4

    # First feature: LineString trajectory
    assert geojson["features"][0]["geometry"]["type"] == "LineString"
    assert geojson["features"][0]["properties"]["direction"] == "BACKWARD"

    # Subsequent features: Polygon origin zones
    for f in geojson["features"][1:]:
        assert f["geometry"]["type"] == "Polygon"
        assert f["properties"]["label"] == "POSSIBLE_SOURCE_ORIGIN_REGION"

    assert geojson["properties"]["is_synthetic"] is True
    assert geojson["properties"]["provenance"] == "SYNTHETIC_SIMULATION"


def test_backward_simulation_cpu_latency_benchmark(uniform_eastward_grid: OceanCurrentGrid):
    """Verify that simulating 50 particles backward over 24h completes in < 150 ms on CPU."""
    env = EnvironmentalFieldProvider(grid=uniform_eastward_grid)
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc),
        duration_hours=24.0,
        timestep_seconds=600,
        particle_count=50,
    )
    sim = BackwardTrajectorySimulator(env=env, config=config)

    t0 = time.perf_counter()
    res = sim.simulate_backward(spill=GeoPoint(lat=2.0, lon=102.0), lookback_hours=24.0)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert res.trajectory.total_steps == 145
    assert elapsed_ms < 150.0, f"Backward simulation took {elapsed_ms:.1f}ms (threshold 150ms)"
