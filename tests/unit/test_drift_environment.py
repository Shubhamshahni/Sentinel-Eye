"""Unit tests for EnvironmentalFieldProvider and surface drift velocity calculations.

Verifies:
1. Bilinear spatial interpolation against an analytical linear field.
2. Boundary handling and out-of-bounds query suppression.
3. Wind leeway calculation, meteorological direction conventions, and Coriolis deflection.
4. Wave Stokes drift calculation (explicit and empirical wind-based).
5. Missing environmental data graceful fallbacks.
6. Component inspection transparency and synthetic provenance.
"""

from datetime import datetime, timezone
import math
import pytest

from core.contracts.cmems_contract import OceanCurrentGrid
from core.contracts.drift_contract import StokesDriftVector, WindVector
from core.contracts.types import BoundingBox, GeoPoint
from core.drift.environment import EnvironmentalFieldProvider


@pytest.fixture
def sample_linear_grid() -> OceanCurrentGrid:
    """Create a 3x3 current grid with known linear velocity values for testing bilinear interpolation."""
    bbox = BoundingBox(min_lat=1.0, max_lat=3.0, min_lon=100.0, max_lon=102.0)
    lats = [1.0, 2.0, 3.0]
    lons = [100.0, 101.0, 102.0]

    # u(lat, lon) = 0.1 * lat + 0.2 * (lon - 100)
    # v(lat, lon) = -0.05 * lat + 0.1 * (lon - 100)
    u_mat = []
    v_mat = []
    for lat in lats:
        u_row = []
        v_row = []
        for lon in lons:
            u_row.append(round(0.1 * lat + 0.2 * (lon - 100.0), 4))
            v_row.append(round(-0.05 * lat + 0.1 * (lon - 100.0), 4))
        u_mat.append(u_row)
        v_mat.append(v_row)

    return OceanCurrentGrid(
        dataset_id="test_linear_grid",
        timestamp=datetime.now(timezone.utc),
        bbox=bbox,
        latitudes=lats,
        longitudes=lons,
        u_velocity=u_mat,
        v_velocity=v_mat,
    )


def test_bilinear_interpolation_analytical_accuracy(sample_linear_grid: OceanCurrentGrid):
    """Verify that bilinear interpolation exactly reproduces values of an analytical linear field."""
    env = EnvironmentalFieldProvider(grid=sample_linear_grid)

    # Test exact grid node
    u, v, valid = env.sample_current(GeoPoint(lat=2.0, lon=101.0))
    assert valid is True
    assert math.isclose(u, 0.1 * 2.0 + 0.2 * 1.0, abs_tol=1e-3)
    assert math.isclose(v, -0.05 * 2.0 + 0.1 * 1.0, abs_tol=1e-3)

    # Test center point inside grid cell: lat=1.5, lon=100.5
    u_mid, v_mid, valid_mid = env.sample_current(GeoPoint(lat=1.5, lon=100.5))
    assert valid_mid is True
    expected_u = 0.1 * 1.5 + 0.2 * 0.5  # 0.15 + 0.10 = 0.25
    expected_v = -0.05 * 1.5 + 0.1 * 0.5  # -0.075 + 0.05 = -0.025
    assert math.isclose(u_mid, expected_u, abs_tol=1e-3)
    assert math.isclose(v_mid, expected_v, abs_tol=1e-3)


def test_boundary_handling_and_out_of_bounds(sample_linear_grid: OceanCurrentGrid):
    """Verify that points outside the grid bounding box return valid=False and zero velocities."""
    env = EnvironmentalFieldProvider(grid=sample_linear_grid)

    # Completely outside
    u, v, valid = env.sample_current(GeoPoint(lat=5.0, lon=105.0))
    assert valid is False
    assert u == 0.0
    assert v == 0.0

    # Just outside latitude
    _, _, valid_lat = env.sample_current(GeoPoint(lat=0.99, lon=101.0))
    assert valid_lat is False

    # Just outside longitude
    _, _, valid_lon = env.sample_current(GeoPoint(lat=2.0, lon=102.01))
    assert valid_lon is False

    # Exactly on boundary
    _, _, valid_edge = env.sample_current(GeoPoint(lat=1.0, lon=100.0))
    assert valid_edge is True


def test_wind_vector_meteorological_conventions():
    """Verify wind vector speed and meteorological origin direction conversion to u/v."""
    # Wind from North (0 deg) at 10 m/s blows TOWARD South -> u=0, v=-10
    w_north = WindVector(speed_mps=10.0, direction_from_deg=0.0)
    assert math.isclose(w_north.u_wind, 0.0, abs_tol=1e-3)
    assert math.isclose(w_north.v_wind, -10.0, abs_tol=1e-3)

    # Wind from East (90 deg) at 10 m/s blows TOWARD West -> u=-10, v=0
    w_east = WindVector(speed_mps=10.0, direction_from_deg=90.0)
    assert math.isclose(w_east.u_wind, -10.0, abs_tol=1e-3)
    assert math.isclose(w_east.v_wind, 0.0, abs_tol=1e-3)

    # Wind from South-West (225 deg) at 10 m/s blows TOWARD North-East -> u > 0, v > 0
    w_sw = WindVector(speed_mps=10.0, direction_from_deg=225.0)
    assert w_sw.u_wind > 0.0
    assert w_sw.v_wind > 0.0
    assert math.isclose(w_sw.u_wind, 10.0 * math.sin(math.radians(45.0)), abs_tol=1e-3)


def test_wind_leeway_and_coriolis_deflection(sample_linear_grid: OceanCurrentGrid):
    """Verify leeway magnitude scaling (3%) and Coriolis deflection rotation."""
    # Wind blowing directly toward North (from 180 deg) at 10 m/s: u=0, v=10
    wind = WindVector(speed_mps=10.0, direction_from_deg=180.0)

    # Zero deflection in NH (lat=5.0)
    env_no_def = EnvironmentalFieldProvider(
        grid=sample_linear_grid,
        wind=wind,
        leeway_factor=0.03,
        leeway_deflection_deg=0.0,
    )
    u_drift, v_drift = env_no_def.compute_wind_drift(GeoPoint(lat=2.0, lon=101.0))
    assert math.isclose(u_drift, 0.0, abs_tol=1e-3)
    assert math.isclose(v_drift, 0.30, abs_tol=1e-3)  # 3% of 10 m/s = 0.30 m/s

    # +10 deg clockwise deflection in NH
    env_nh = EnvironmentalFieldProvider(
        grid=sample_linear_grid,
        wind=wind,
        leeway_factor=0.03,
        leeway_deflection_deg=10.0,
    )
    u_nh, v_nh = env_nh.compute_wind_drift(GeoPoint(lat=2.0, lon=101.0))
    # Clockwise turns North toward East -> u > 0, v slightly reduced
    assert u_nh > 0.0
    assert v_nh < 0.30
    assert math.isclose(math.hypot(u_nh, v_nh), 0.30, abs_tol=1e-3)

    # -10 deg counterclockwise deflection in SH (lat=-5.0)
    u_sh, v_sh = env_nh.compute_wind_drift(GeoPoint(lat=-5.0, lon=101.0))
    # Counterclockwise turns North toward West -> u < 0
    assert u_sh < 0.0
    assert v_sh < 0.30
    assert math.isclose(math.hypot(u_sh, v_sh), 0.30, abs_tol=1e-3)


def test_stokes_drift_explicit_and_empirical(sample_linear_grid: OceanCurrentGrid):
    """Verify explicit wave Stokes drift and empirical wind-based parameterization."""
    # 1. Explicit Stokes vector
    stokes_explicit = StokesDriftVector(u_stokes=0.05, v_stokes=-0.02)
    env_explicit = EnvironmentalFieldProvider(
        grid=sample_linear_grid,
        stokes=stokes_explicit,
    )
    u_s, v_s = env_explicit.compute_stokes_drift(GeoPoint(lat=2.0, lon=101.0))
    assert math.isclose(u_s, 0.05, abs_tol=1e-4)
    assert math.isclose(v_s, -0.02, abs_tol=1e-4)

    # 2. Empirical wind-based Stokes drift (1.2% of wind speed)
    # Wind from 270 (blowing East at 10 m/s: u=10, v=0)
    wind = WindVector(speed_mps=10.0, direction_from_deg=270.0)
    env_empirical = EnvironmentalFieldProvider(
        grid=sample_linear_grid,
        wind=wind,
        stokes_factor=0.012,
    )
    u_emp, v_emp = env_empirical.compute_stokes_drift(GeoPoint(lat=2.0, lon=101.0))
    assert math.isclose(u_emp, 0.12, abs_tol=1e-3)  # 1.2% of 10 m/s = 0.12 m/s
    assert math.isclose(v_emp, 0.0, abs_tol=1e-3)


def test_missing_environmental_data_fallbacks(sample_linear_grid: OceanCurrentGrid):
    """Verify graceful handling when wind or Stokes drift data are missing."""
    env_current_only = EnvironmentalFieldProvider(grid=sample_linear_grid, wind=None, stokes=None)
    assert env_current_only.wind_applied is False
    assert env_current_only.stokes_applied is False

    point = GeoPoint(lat=2.0, lon=101.0)
    u_w, v_w = env_current_only.compute_wind_drift(point)
    u_s, v_s = env_current_only.compute_stokes_drift(point)
    assert u_w == 0.0 and v_w == 0.0
    assert u_s == 0.0 and v_s == 0.0

    # Total drift equals current alone
    u_tot, v_tot, valid = env_current_only.get_total_drift_velocity(point)
    u_c, v_c, _ = env_current_only.sample_current(point)
    assert valid is True
    assert math.isclose(u_tot, u_c, abs_tol=1e-4)
    assert math.isclose(v_tot, v_c, abs_tol=1e-4)


def test_drift_components_inspection_transparency(sample_linear_grid: OceanCurrentGrid):
    """Verify that all individual drift contributions are separately inspectable."""
    wind = WindVector(speed_mps=10.0, direction_from_deg=180.0)
    stokes = StokesDriftVector(u_stokes=0.02, v_stokes=0.01)

    env = EnvironmentalFieldProvider(
        grid=sample_linear_grid,
        wind=wind,
        stokes=stokes,
        leeway_factor=0.03,
        leeway_deflection_deg=0.0,
    )

    point = GeoPoint(lat=2.0, lon=101.0)
    inspection = env.inspect_drift_components(point)

    assert inspection["is_in_bounds"] is True
    assert "current_velocity_mps" in inspection
    assert "wind_leeway_mps" in inspection
    assert "stokes_drift_mps" in inspection
    assert "total_drift_velocity_mps" in inspection
    assert inspection["wind_applied"] is True
    assert inspection["stokes_applied"] is True
    assert inspection["is_synthetic"] is True

    # Total vector sum verification
    u_sum = (
        inspection["current_velocity_mps"]["u"]
        + inspection["wind_leeway_mps"]["u"]
        + inspection["stokes_drift_mps"]["u"]
    )
    v_sum = (
        inspection["current_velocity_mps"]["v"]
        + inspection["wind_leeway_mps"]["v"]
        + inspection["stokes_drift_mps"]["v"]
    )
    assert math.isclose(inspection["total_drift_velocity_mps"]["u"], u_sum, abs_tol=1e-3)
    assert math.isclose(inspection["total_drift_velocity_mps"]["v"], v_sum, abs_tol=1e-3)
