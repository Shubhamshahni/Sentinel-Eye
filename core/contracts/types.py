"""Common primitive types, coordinate bounds, and enums."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, Tuple
from pydantic import BaseModel, Field, model_validator


class PolarizationEnum(str, Enum):
    """SAR microwave radar polarization modes."""

    VV = "VV"
    VH = "VH"
    HH = "HH"
    HV = "HV"


class GeoPoint(BaseModel):
    """Geographic point representing a WGS-84 coordinate."""

    lat: float = Field(..., ge=-90.0, le=90.0, description="Latitude in decimal degrees [-90, 90]")
    lon: float = Field(..., ge=-180.0, le=180.0, description="Longitude in decimal degrees [-180, 180]")

    def to_tuple(self) -> Tuple[float, float]:
        """Return coordinate as (latitude, longitude) tuple."""
        return (self.lat, self.lon)


class BoundingBox(BaseModel):
    """Geographic bounding box defined by minimum and maximum latitude/longitude."""

    min_lat: float = Field(..., ge=-90.0, le=90.0, description="Minimum latitude (South)")
    min_lon: float = Field(..., ge=-180.0, le=180.0, description="Minimum longitude (West)")
    max_lat: float = Field(..., ge=-90.0, le=90.0, description="Maximum latitude (North)")
    max_lon: float = Field(..., ge=-180.0, le=180.0, description="Maximum longitude (East)")

    @model_validator(mode="after")
    def validate_bounds(self) -> "BoundingBox":
        """Verify that min values do not exceed max values."""
        if self.min_lat > self.max_lat:
            raise ValueError(f"min_lat ({self.min_lat}) cannot be greater than max_lat ({self.max_lat})")
        if self.min_lon > self.max_lon:
            raise ValueError(f"min_lon ({self.min_lon}) cannot be greater than max_lon ({self.max_lon})")
        return self

    def contains(self, point: GeoPoint) -> bool:
        """Check if a GeoPoint is contained within this bounding box."""
        return (
            self.min_lat <= point.lat <= self.max_lat
            and self.min_lon <= point.lon <= self.max_lon
        )

    def to_tuple(self) -> Tuple[float, float, float, float]:
        """Return (min_lat, min_lon, max_lat, max_lon) tuple."""
        return (self.min_lat, self.min_lon, self.max_lat, self.max_lon)

    def to_geojson_polygon(self) -> Dict[str, Any]:
        """Convert bounding box to GeoJSON Polygon geometry dictionary."""
        return {
            "type": "Polygon",
            "coordinates": [
                [
                    [self.min_lon, self.min_lat],
                    [self.max_lon, self.min_lat],
                    [self.max_lon, self.max_lat],
                    [self.min_lon, self.max_lat],
                    [self.min_lon, self.min_lat],
                ]
            ],
        }


class TimestampRange(BaseModel):
    """Temporal interval defined by start and end timestamps."""

    start_time: datetime = Field(..., description="Start of time interval (UTC)")
    end_time: datetime = Field(..., description="End of time interval (UTC)")

    @model_validator(mode="after")
    def validate_range(self) -> "TimestampRange":
        """Verify that start_time does not occur after end_time."""
        if self.start_time > self.end_time:
            raise ValueError(f"start_time ({self.start_time}) cannot be later than end_time ({self.end_time})")
        return self

    def contains(self, dt: datetime) -> bool:
        """Check if a given datetime falls within this range."""
        return self.start_time <= dt <= self.end_time
