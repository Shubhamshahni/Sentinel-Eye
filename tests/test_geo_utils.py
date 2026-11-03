"""Unit tests for geospatial calculations, bounding box topology, and track interpolation."""

from datetime import datetime, timezone
import pytest
import math

from core.contracts.types import BoundingBox, GeoPoint
from core.utils.geo import (
    bbox_contains,
    bbox_intersection,
    bbox_intersects,
    calculate_bbox,
    haversine_distance,
    interpolate_position,
)


def test_haversine_zero_distance():
    """Verify distance between identical points is zero."""
    p = GeoPoint(lat=1.3521, lon=103.8198)
    assert haversine_distance(p, p, unit="km") == 0.0
    assert haversine_distance(p, p, unit="nm") == 0.0
    assert haversine_distance(p, p, unit="m") == 0.0


def test_haversine_known_distance_singapore_to_kl():
    """Verify great-circle distance between Singapore and Kuala Lumpur (~316 km)."""
    p_singapore = GeoPoint(lat=1.3521, lon=103.8198)
    p_kl = GeoPoint(lat=3.1390, lon=101.6869)

    dist_km = haversine_distance(p_singapore, p_kl, unit="km")
    dist_nm = haversine_distance(p_singapore, p_kl, unit="nm")
    dist_m = haversine_distance(p_singapore, p_kl, unit="m")

    # Known distance is ~309-316 km (tolerating ~2% sphere curvature variation)
    assert 300.0 <= dist_km <= 325.0
    # Ratio checks
    assert math.isclose(dist_km, dist_nm * 1.852, rel_tol=0.01)
    assert math.isclose(dist_m, dist_km * 1000.0, rel_tol=1e-5)


def test_haversine_invalid_unit():
    """Verify unsupported distance unit raises ValueError."""
    p1 = GeoPoint(lat=0.0, lon=0.0)
    p2 = GeoPoint(lat=1.0, lon=1.0)
    with pytest.raises(ValueError):
        haversine_distance(p1, p2, unit="miles")


def test_bbox_contains():
    """Verify point-in-bounding-box logic."""
    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=2.0, max_lon=104.0)

    assert bbox_contains(bbox, GeoPoint(lat=1.5, lon=103.5))
    assert bbox_contains(bbox, GeoPoint(lat=1.0, lon=103.0))  # Corner boundary
    assert not bbox_contains(bbox, GeoPoint(lat=0.99, lon=103.5))
    assert not bbox_contains(bbox, GeoPoint(lat=1.5, lon=104.01))


def test_bbox_intersects_and_intersection():
    """Verify bounding box intersection checks and sub-box extraction."""
    b1 = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=3.0, max_lon=105.0)
    b2 = BoundingBox(min_lat=2.0, min_lon=104.0, max_lat=4.0, max_lon=106.0)
    b3 = BoundingBox(min_lat=5.0, min_lon=110.0, max_lat=6.0, max_lon=111.0)

    # Overlapping boxes
    assert bbox_intersects(b1, b2)
    inter = bbox_intersection(b1, b2)
    assert inter is not None
    assert inter.min_lat == 2.0
    assert inter.min_lon == 104.0
    assert inter.max_lat == 3.0
    assert inter.max_lon == 105.0

    # Disjoint boxes
    assert not bbox_intersects(b1, b3)
    assert bbox_intersection(b1, b3) is None


def test_calculate_bbox():
    """Verify computing encompassing bounding box from a sequence of points."""
    points = [
        GeoPoint(lat=1.2, lon=103.4),
        GeoPoint(lat=1.8, lon=103.2),
        GeoPoint(lat=1.5, lon=104.1),
    ]
    bbox = calculate_bbox(points)
    assert bbox.min_lat == 1.2
    assert bbox.max_lat == 1.8
    assert bbox.min_lon == 103.2
    assert bbox.max_lon == 104.1

    with pytest.raises(ValueError):
        calculate_bbox([])


def test_interpolate_position_halfway():
    """Verify linear interpolation exactly halfway between two timestamps."""
    t1 = datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 3, 11, 0, tzinfo=timezone.utc)
    target = datetime(2026, 11, 3, 10, 30, tzinfo=timezone.utc)

    p1 = GeoPoint(lat=1.0, lon=103.0)
    p2 = GeoPoint(lat=2.0, lon=105.0)

    interp = interpolate_position(p1, t1, p2, t2, target)
    assert math.isclose(interp.lat, 1.5, abs_tol=1e-5)
    assert math.isclose(interp.lon, 104.0, abs_tol=1e-5)


def test_interpolate_position_boundaries_and_zero_duration():
    """Verify interpolation at exact endpoints and zero duration."""
    t1 = datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 3, 11, 0, tzinfo=timezone.utc)

    p1 = GeoPoint(lat=1.0, lon=103.0)
    p2 = GeoPoint(lat=2.0, lon=105.0)

    # At t1
    at_t1 = interpolate_position(p1, t1, p2, t2, t1)
    assert math.isclose(at_t1.lat, 1.0)
    assert math.isclose(at_t1.lon, 103.0)

    # At t2
    at_t2 = interpolate_position(p1, t1, p2, t2, t2)
    assert math.isclose(at_t2.lat, 2.0)
    assert math.isclose(at_t2.lon, 105.0)

    # Zero duration (t1 == t2)
    same_t = interpolate_position(p1, t1, p2, t1, t1)
    assert math.isclose(same_t.lat, 1.0)
    assert math.isclose(same_t.lon, 103.0)
