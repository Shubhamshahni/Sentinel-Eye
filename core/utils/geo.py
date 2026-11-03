"""Geospatial distance, bounding-box topology, and track interpolation utilities."""

import math
from datetime import datetime
from typing import Optional, Sequence

from core.contracts.types import BoundingBox, GeoPoint

# Earth radius constants
EARTH_RADIUS_KM = 6371.0088
EARTH_RADIUS_NM = 3440.065
EARTH_RADIUS_M = 6371008.8


def haversine_distance(p1: GeoPoint, p2: GeoPoint, unit: str = "km") -> float:
    """Calculate great-circle distance between two GeoPoints using Haversine formula.

    Args:
        p1: Origin GeoPoint (lat, lon).
        p2: Destination GeoPoint (lat, lon).
        unit: Output distance unit: 'km' (kilometers), 'nm' (nautical miles), 'm' (meters).

    Returns:
        Great-circle distance in requested units.
    """
    lat1_rad = math.radians(p1.lat)
    lat2_rad = math.radians(p2.lat)
    d_lat = math.radians(p2.lat - p1.lat)
    d_lon = math.radians(p2.lon - p1.lon)

    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(d_lon / 2.0) ** 2
    )
    # Clamp for numerical stability
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

    unit_lower = unit.lower().strip()
    if unit_lower in ("km", "kilometer", "kilometers"):
        return EARTH_RADIUS_KM * c
    elif unit_lower in ("nm", "nmi", "nautical_mile", "nautical_miles"):
        return EARTH_RADIUS_NM * c
    elif unit_lower in ("m", "meter", "meters"):
        return EARTH_RADIUS_M * c
    else:
        raise ValueError(f"Unsupported distance unit '{unit}'. Use 'km', 'nm', or 'm'.")


def bbox_contains(bbox: BoundingBox, point: GeoPoint) -> bool:
    """Check if point lies within the bounding box boundaries."""
    return (
        bbox.min_lat <= point.lat <= bbox.max_lat
        and bbox.min_lon <= point.lon <= bbox.max_lon
    )


def bbox_intersects(bbox1: BoundingBox, bbox2: BoundingBox) -> bool:
    """Determine whether two bounding boxes overlap."""
    lat_overlap = not (bbox1.max_lat < bbox2.min_lat or bbox1.min_lat > bbox2.max_lat)
    lon_overlap = not (bbox1.max_lon < bbox2.min_lon or bbox1.min_lon > bbox2.max_lon)
    return lat_overlap and lon_overlap


def bbox_intersection(bbox1: BoundingBox, bbox2: BoundingBox) -> Optional[BoundingBox]:
    """Calculate the intersecting sub-box between two bounding boxes.

    Returns:
        Intersecting BoundingBox or None if they do not overlap.
    """
    if not bbox_intersects(bbox1, bbox2):
        return None

    min_lat = max(bbox1.min_lat, bbox2.min_lat)
    max_lat = min(bbox1.max_lat, bbox2.max_lat)
    min_lon = max(bbox1.min_lon, bbox2.min_lon)
    max_lon = min(bbox1.max_lon, bbox2.max_lon)

    return BoundingBox(
        min_lat=min_lat,
        min_lon=min_lon,
        max_lat=max_lat,
        max_lon=max_lon,
    )


def calculate_bbox(points: Sequence[GeoPoint]) -> BoundingBox:
    """Calculate minimum bounding box enclosing a sequence of points."""
    if not points:
        raise ValueError("Cannot calculate bounding box from an empty points list")

    min_lat = min(p.lat for p in points)
    max_lat = max(p.lat for p in points)
    min_lon = min(p.lon for p in points)
    max_lon = max(p.lon for p in points)

    return BoundingBox(
        min_lat=min_lat,
        min_lon=min_lon,
        max_lat=max_lat,
        max_lon=max_lon,
    )


def interpolate_position(
    p1: GeoPoint,
    t1: datetime,
    p2: GeoPoint,
    t2: datetime,
    target_time: datetime,
) -> GeoPoint:
    """Linearly interpolate geographic coordinates along a vessel track at target_time.

    Args:
        p1: Position at t1.
        t1: Timestamp of initial position.
        p2: Position at t2.
        t2: Timestamp of final position.
        target_time: Timestamp at which intermediate position is desired.

    Returns:
        Interpolated GeoPoint.
    """
    total_duration = (t2 - t1).total_seconds()
    if total_duration == 0.0:
        return GeoPoint(lat=p1.lat, lon=p1.lon)

    elapsed = (target_time - t1).total_seconds()
    ratio = elapsed / total_duration

    # Handle meridian longitude wrapping if crossing antimeridian (-180 / +180)
    d_lon = p2.lon - p1.lon
    if d_lon > 180.0:
        d_lon -= 360.0
    elif d_lon < -180.0:
        d_lon += 360.0

    interp_lat = p1.lat + ratio * (p2.lat - p1.lat)
    interp_lon = p1.lon + ratio * d_lon

    # Clamp and normalize
    interp_lat = max(-90.0, min(90.0, interp_lat))
    if interp_lon > 180.0:
        interp_lon -= 360.0
    elif interp_lon < -180.0:
        interp_lon += 360.0

    return GeoPoint(lat=interp_lat, lon=interp_lon)
