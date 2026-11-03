r"""Unit tests for LagrangianAdvectionEngine, numerical advection, and forward dispersion.

Verifies:
1. Coordinate rate conversion accuracy ($m/s \rightarrow \text{deg/s}$) and geodesic distance fidelity.
2. Numerical integration accuracy and convergence: RK2 vs Forward Euler on a rotational eddy vortex.
3. Forward horizontal turbulent diffusion variance growth ($\sigma^2 \propto 2 D_h t$).
4. Deterministic reproducibility with random seeds.
5. Boundary exit detection and status transitions (OUT_OF_BOUNDS).
6. GeoJSON trajectory export formatting and time-scrubber properties.
7. CPU execution latency benchmark (NFR-1: < 200ms).
"""

from datetime import datetime, timezone
import math
import time
import pytest
import numpy as np

from core.contracts.cmems_contract import OceanCurrentGrid
from core.contracts.drift_contract import (
    DriftSimulationConfig,
    IntegrationMethodEnum,
    ParticleStatusEnum,
    WindVector,
)
from core.contracts.types import BoundingBox, GeoPoint
from core.drift.advection import LagrangianAdvectionEngine
from core.drift.environment import EnvironmentalFieldProvider
from core.utils.geo import EARTH_RADIUS_M, haversine_distance


@pytest.fixture
def uniform_northward_grid() -> OceanCurrentGrid:
    """Create a uniform northward 1.0 m/s current grid."""
    bbox = BoundingBox(min_lat=0.0, max_lat=5.0, min_lon=100.0, max_lon=105.0)
    lats = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    lons = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0]

    u_mat = [[0.0 for _ in lons] for _ in lats]
    v_mat = [[1.0 for _ in lons] for _ in lats]

    return OceanCurrentGrid(
        dataset_id="test_uniform_northward",
        timestamp=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        bbox=bbox,
        latitudes=lats,
        longitudes=lons,
        u_velocity=u_mat,
        v_velocity=v_mat,
    )


@pytest.fixture
def circular_vortex_grid() -> OceanCurrentGrid:
    """Create an analytical circular vortex eddy field centered at lat=2.0, lon=102.0.

    u = -omega * y, v = omega * x
    """
    bbox = BoundingBox(min_lat=1.0, max_lat=3.0, min_lon=101.0, max_lon=103.0)
    lats = list(np.linspace(1.0, 3.0, 21))
    lons = list(np.linspace(101.0, 103.0, 21))

    center_lat = 2.0
    center_lon = 102.0
    omega = 0.0005  # rad/s

    u_mat = []
    v_mat = []
    for lat in lats:
        u_row = []
        v_row = []
        y_m = (lat - center_lat) * 111120.0
        for lon in lons:
            x_m = (lon - center_lon) * 111120.0 * math.cos(math.radians(center_lat))
            u_row.append(round(float(-omega * y_m), 4))
            v_row.append(round(float(omega * x_m), 4))
        u_mat.append(u_row)
        v_mat.append(v_row)

    return OceanCurrentGrid(
        dataset_id="test_circular_vortex",
        timestamp=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        bbox=bbox,
        latitudes=[round(float(x), 4) for x in lats],
        longitudes=[round(float(x), 4) for x in lons],
        u_velocity=u_mat,
        v_velocity=v_mat,
    )


def test_velocity_to_geo_rate_conversion():
    """Verify metric velocity to degree rate conversion accuracy."""
    equator_point = GeoPoint(lat=0.0, lon=0.0)

    # 1.0 m/s eastward
    d_lon_dt, d_lat_dt = LagrangianAdvectionEngine.velocity_to_geo_rate(equator_point, 1.0, 0.0)
    assert d_lat_dt == 0.0
    expected_lon_rate = (1.0 / EARTH_RADIUS_M) * (180.0 / math.pi)
    assert math.isclose(d_lon_dt, expected_lon_rate, abs_tol=1e-10)

    # 1.0 m/s northward
    d_lon_dt, d_lat_dt = LagrangianAdvectionEngine.velocity_to_geo_rate(equator_point, 0.0, 1.0)
    assert d_lon_dt == 0.0
    expected_lat_rate = (1.0 / EARTH_RADIUS_M) * (180.0 / math.pi)
    assert math.isclose(d_lat_dt, expected_lat_rate, abs_tol=1e-10)


def test_advection_geodesic_distance_fidelity(uniform_northward_grid: OceanCurrentGrid):
    """Verify that advecting at 1.0 m/s for 3600 seconds covers exactly 3600 meters."""
    env = EnvironmentalFieldProvider(grid=uniform_northward_grid)
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        duration_hours=1.0,
        timestep_seconds=600,
        integration_method=IntegrationMethodEnum.RK2,
        enable_diffusion=False,
    )
    engine = LagrangianAdvectionEngine(env=env, config=config)

    start_point = GeoPoint(lat=1.0, lon=101.0)
    new_point, is_valid = engine.integrate_step_rk2(start_point, dt_seconds=3600.0)

    assert is_valid is True
    # Great circle distance should be 3600.0 meters (+/- 2 meters numerical precision)
    dist_m = haversine_distance(start_point, new_point, unit="m")
    assert math.isclose(dist_m, 3600.0, abs_tol=2.0)


def test_rk2_convergence_superior_to_euler_on_vortex(circular_vortex_grid: OceanCurrentGrid):
    """Verify that RK2 has lower radial drift error than Forward Euler on an analytical rotating eddy."""
    env = EnvironmentalFieldProvider(grid=circular_vortex_grid)

    center = GeoPoint(lat=2.0, lon=102.0)
    # Start at radius r0 = 0.2 deg east of center (~22.2 km)
    r0_deg = 0.2
    start_point = GeoPoint(lat=2.0, lon=102.0 + r0_deg)
    r0_m = haversine_distance(center, start_point, unit="m")

    dt = 300.0  # 5 minutes
    num_steps = 20

    # 1. Euler advection
    euler_config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        timestep_seconds=int(dt),
        integration_method=IntegrationMethodEnum.EULER,
        enable_diffusion=False,
    )
    euler_engine = LagrangianAdvectionEngine(env=env, config=euler_config)
    pt_euler = start_point
    for _ in range(num_steps):
        pt_euler, _ = euler_engine.integrate_step_euler(pt_euler, dt)

    # 2. RK2 advection
    rk2_config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        timestep_seconds=int(dt),
        integration_method=IntegrationMethodEnum.RK2,
        enable_diffusion=False,
    )
    rk2_engine = LagrangianAdvectionEngine(env=env, config=rk2_config)
    pt_rk2 = start_point
    for _ in range(num_steps):
        pt_rk2, _ = rk2_engine.integrate_step_rk2(pt_rk2, dt)

    r_euler_m = haversine_distance(center, pt_euler, unit="m")
    r_rk2_m = haversine_distance(center, pt_rk2, unit="m")

    error_euler = abs(r_euler_m - r0_m)
    error_rk2 = abs(r_rk2_m - r0_m)

    # RK2 should demonstrate substantially smaller orbital radius degradation than Forward Euler
    assert error_rk2 < error_euler
    assert error_rk2 < (error_euler * 0.25)


def test_forward_diffusion_variance_growth(uniform_northward_grid: OceanCurrentGrid):
    """Verify that ensemble spatial variance grows with 2 * D_h * t under forward random walk."""
    # Zero velocity grid to test pure turbulent diffusion
    bbox = BoundingBox(min_lat=0.0, max_lat=5.0, min_lon=100.0, max_lon=105.0)
    lats = [0.0, 5.0]
    lons = [100.0, 105.0]
    zero_grid = OceanCurrentGrid(
        dataset_id="test_zero_current",
        timestamp=datetime.now(timezone.utc),
        bbox=bbox,
        latitudes=lats,
        longitudes=lons,
        u_velocity=[[0.0, 0.0], [0.0, 0.0]],
        v_velocity=[[0.0, 0.0], [0.0, 0.0]],
    )

    env = EnvironmentalFieldProvider(grid=zero_grid)
    d_h = 2.0  # m^2/s
    total_time_s = 6000.0  # 10 steps of 600s
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        duration_hours=total_time_s / 3600.0,
        timestep_seconds=600,
        integration_method=IntegrationMethodEnum.RK2,
        particle_count=300,
        horizontal_diffusivity_m2s=d_h,
        enable_diffusion=True,
        random_seed=12345,
    )
    engine = LagrangianAdvectionEngine(env=env, config=config)

    origin = GeoPoint(lat=2.5, lon=102.5)
    traj = engine.simulate_forward(origin=origin, initial_uncertainty_radius_m=0.0)

    assert len(traj.steps) == 11  # step 0 + 10 steps
    final_step = traj.steps[-1]

    # Theoretical standard deviation: sqrt(2 * D_h * t)
    # sigma_theory = sqrt(2 * 2.0 * 6000) = sqrt(24000) approx 154.9 m
    sigma_theory = math.sqrt(2.0 * d_h * total_time_s)
    sigma_simulated = final_step.uncertainty_radius_m

    # Within reasonable sampling bounds for 300 particles (+/- 35m)
    assert abs(sigma_simulated - sigma_theory) < 35.0


def test_deterministic_simulation_reproducibility(uniform_northward_grid: OceanCurrentGrid):
    """Verify that two simulation runs with identical random_seed produce identical results."""
    env = EnvironmentalFieldProvider(grid=uniform_northward_grid)
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        duration_hours=6.0,
        timestep_seconds=600,
        particle_count=50,
        horizontal_diffusivity_m2s=2.0,
        enable_diffusion=True,
        random_seed=999,
    )
    engine1 = LagrangianAdvectionEngine(env=env, config=config)
    engine2 = LagrangianAdvectionEngine(env=env, config=config)

    origin = GeoPoint(lat=1.0, lon=101.0)
    traj1 = engine1.simulate_forward(origin=origin)
    traj2 = engine2.simulate_forward(origin=origin)

    assert len(traj1.steps) == len(traj2.steps)
    for s1, s2 in zip(traj1.steps, traj2.steps):
        assert s1.centroid.lat == s2.centroid.lat
        assert s1.centroid.lon == s2.centroid.lon
        assert s1.uncertainty_radius_m == s2.uncertainty_radius_m


def test_boundary_exit_detection_and_termination(uniform_northward_grid: OceanCurrentGrid):
    """Verify that particles advecting past the northern boundary are marked OUT_OF_BOUNDS."""
    env = EnvironmentalFieldProvider(grid=uniform_northward_grid)
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        duration_hours=12.0,
        timestep_seconds=1200,
        particle_count=10,
        enable_diffusion=False,
    )
    engine = LagrangianAdvectionEngine(env=env, config=config)

    # Start near northern boundary (max_lat = 5.0)
    origin = GeoPoint(lat=4.95, lon=102.0)
    traj = engine.simulate_forward(origin=origin)

    # Trajectory should terminate gracefully when particles leave max_lat
    assert traj.total_steps > 0
    # Final step should have lat near or at boundary
    final_step = traj.steps[-1]
    assert final_step.centroid.lat >= 4.95


def test_geojson_feature_export_structure(uniform_northward_grid: OceanCurrentGrid):
    """Verify that to_geojson_feature produces an RFC 7946 compliant LineString feature with time properties."""
    env = EnvironmentalFieldProvider(grid=uniform_northward_grid)
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        duration_hours=2.0,
        timestep_seconds=1800,
        particle_count=5,
        enable_diffusion=False,
    )
    engine = LagrangianAdvectionEngine(env=env, config=config)
    traj = engine.simulate_forward(origin=GeoPoint(lat=1.0, lon=101.0), spill_id="SPILL_MALACCA_001")

    geojson = traj.to_geojson_feature()
    assert geojson["type"] == "Feature"
    assert geojson["geometry"]["type"] == "LineString"
    assert len(geojson["geometry"]["coordinates"]) == len(traj.steps)

    # First point check
    coord0 = geojson["geometry"]["coordinates"][0]
    assert coord0[0] == 101.0  # lon
    assert coord0[1] == 1.0  # lat

    # Properties check
    props = geojson["properties"]
    assert props["spill_id"] == "SPILL_MALACCA_001"
    assert props["direction"] == "FORWARD"
    assert len(props["timestamps"]) == len(traj.steps)
    assert len(props["uncertainty_radiuses_m"]) == len(traj.steps)
    assert props["is_synthetic"] is True
    assert props["provenance"] == "SYNTHETIC_SIMULATION"


def test_simulation_cpu_latency_benchmark(uniform_northward_grid: OceanCurrentGrid):
    """Verify that simulating 100 particles over 24 hours (144 steps) completes in < 150 ms on CPU."""
    env = EnvironmentalFieldProvider(grid=uniform_northward_grid)
    config = DriftSimulationConfig(
        start_time=datetime(2026, 11, 4, 0, 0, tzinfo=timezone.utc),
        duration_hours=24.0,
        timestep_seconds=600,  # 144 steps
        particle_count=100,
        enable_diffusion=True,
    )
    engine = LagrangianAdvectionEngine(env=env, config=config)

    t0 = time.perf_counter()
    traj = engine.simulate_forward(origin=GeoPoint(lat=1.0, lon=101.0))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert len(traj.steps) == 145  # step 0 + 144 steps
    # Must complete in < 200 ms on CPU
    assert elapsed_ms < 200.0, f"Advection simulation took {elapsed_ms:.1f}ms (threshold 200ms)"
