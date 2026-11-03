"""Copernicus Marine (CMEMS) ocean current contracts and drift simulation requests."""

from datetime import datetime
from typing import List
from pydantic import BaseModel, Field, model_validator

from core.contracts.types import BoundingBox, GeoPoint


class OceanCurrentGrid(BaseModel):
    """Grid container for ocean current vector velocities (u: eastward, v: northward)."""

    dataset_id: str = Field(..., description="CMEMS product identifier or local dataset name")
    timestamp: datetime = Field(..., description="UTC valid timestamp of current observations or model forecast")
    bbox: BoundingBox = Field(..., description="Geographic bounding box spanning the grid")
    depth: float = Field(default=0.0, ge=0.0, description="Depth level in meters (0.0 represents surface)")
    latitudes: List[float] = Field(..., min_length=1, description="Grid latitude coordinates in ascending order")
    longitudes: List[float] = Field(..., min_length=1, description="Grid longitude coordinates in ascending order")
    u_velocity: List[List[float]] = Field(..., description="Eastward water velocity matrix (m/s) [n_lat x n_lon]")
    v_velocity: List[List[float]] = Field(..., description="Northward water velocity matrix (m/s) [n_lat x n_lon]")

    @model_validator(mode="after")
    def validate_grid_dimensions(self) -> "OceanCurrentGrid":
        n_lat = len(self.latitudes)
        n_lon = len(self.longitudes)

        if len(self.u_velocity) != n_lat:
            raise ValueError(
                f"u_velocity row count ({len(self.u_velocity)}) does not match latitudes length ({n_lat})"
            )
        for r_idx, row in enumerate(self.u_velocity):
            if len(row) != n_lon:
                raise ValueError(
                    f"u_velocity row {r_idx} column count ({len(row)}) does not match longitudes length ({n_lon})"
                )

        if len(self.v_velocity) != n_lat:
            raise ValueError(
                f"v_velocity row count ({len(self.v_velocity)}) does not match latitudes length ({n_lat})"
            )
        for r_idx, row in enumerate(self.v_velocity):
            if len(row) != n_lon:
                raise ValueError(
                    f"v_velocity row {r_idx} column count ({len(row)}) does not match longitudes length ({n_lon})"
                )

        return self

    @property
    def resolution_deg(self) -> float:
        """Estimate average grid resolution in degrees."""
        if len(self.latitudes) > 1:
            return abs(self.latitudes[1] - self.latitudes[0])
        elif len(self.longitudes) > 1:
            return abs(self.longitudes[1] - self.longitudes[0])
        return 0.1


class DriftRequest(BaseModel):
    """Configuration request for a 2D Lagrangian ocean surface drift trajectory simulation."""

    start_point: GeoPoint = Field(..., description="Initial origin point of spill or floating entity")
    start_time: datetime = Field(..., description="Release UTC start time")
    duration_hours: float = Field(..., gt=0.0, le=168.0, description="Simulation duration in hours (up to 7 days)")
    particle_count: int = Field(default=100, gt=0, le=10000, description="Number of Monte Carlo Lagrangian particles")
    timestep_seconds: int = Field(default=3600, gt=0, le=86400, description="Euler/Runge-Kutta numerical integration timestep")
