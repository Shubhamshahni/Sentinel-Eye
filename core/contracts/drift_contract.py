"""Ocean drift trajectory simulation, particle advection, and environmental forcing contracts.

Defines schemas for wind vectors, wave Stokes drift, numerical advection configurations,
particle tracking states, and trajectory ensembles with uncertainty modeling.
"""

from datetime import datetime
from enum import Enum
import math
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator

from core.contracts.types import GeoPoint


class IntegrationMethodEnum(str, Enum):
    """Numerical integration algorithms for particle advection."""

    EULER = "EULER"
    """First-order Forward Euler integration."""

    RK2 = "RK2"
    """Second-order Runge-Kutta (Midpoint / Heun) integration."""

    RK4 = "RK4"
    """Fourth-order Runge-Kutta integration."""


class ParticleStatusEnum(str, Enum):
    """Operational status of a Lagrangian particle during numerical tracking."""

    ACTIVE = "ACTIVE"
    """Particle is actively advecting within the spatial hydrodynamic domain."""

    OUT_OF_BOUNDS = "OUT_OF_BOUNDS"
    """Particle has advected outside the valid spatial boundaries of the current grid."""

    STRANDED = "STRANDED"
    """Particle has beached on land or reached coastline boundary."""

    COMPLETED = "COMPLETED"
    """Particle reached terminal simulation duration."""


class WindVector(BaseModel):
    """10-meter surface wind vector and meteorological direction conventions.

    Follows oceanographic / meteorological convention:
    - direction_from_deg: angle from which the wind is blowing (0=North, 90=East, 180=South, 270=West).
    - u_wind: eastward velocity component (blowing TOWARD east).
    - v_wind: northward velocity component (blowing TOWARD north).
    """

    speed_mps: float = Field(..., ge=0.0, description="10m wind speed in m/s")
    direction_from_deg: float = Field(
        ...,
        ge=0.0,
        lt=360.0,
        description="Wind origin direction in degrees from true North [0.0 - 360.0)",
    )
    u_wind: float = Field(default=0.0, description="Eastward wind velocity component in m/s")
    v_wind: float = Field(default=0.0, description="Northward wind velocity component in m/s")
    is_synthetic: bool = Field(default=True, description="Flag indicating synthetic demonstration provenance")
    provenance: str = Field(default="SYNTHETIC_SIMULATION", description="Provenance metadata string")

    @model_validator(mode="after")
    def compute_velocity_components(self) -> "WindVector":
        """Compute u and v velocity components from speed and meteorological direction if not explicitly set."""
        if self.u_wind == 0.0 and self.v_wind == 0.0 and self.speed_mps > 0.0:
            rad = math.radians(self.direction_from_deg)
            # Wind from direction theta blows toward theta + 180 deg
            # u = -speed * sin(theta), v = -speed * cos(theta)
            object.__setattr__(self, "u_wind", round(-self.speed_mps * math.sin(rad), 4))
            object.__setattr__(self, "v_wind", round(-self.speed_mps * math.cos(rad), 4))
        return self


class StokesDriftVector(BaseModel):
    """Wave-induced Stokes drift surface velocity components."""

    u_stokes: float = Field(default=0.0, description="Eastward Stokes drift velocity in m/s")
    v_stokes: float = Field(default=0.0, description="Northward Stokes drift velocity in m/s")
    is_synthetic: bool = Field(default=True, description="Flag indicating synthetic demonstration provenance")
    provenance: str = Field(default="SYNTHETIC_SIMULATION", description="Provenance metadata string")

    @property
    def speed_mps(self) -> float:
        """Magnitude of Stokes drift velocity in m/s."""
        return math.hypot(self.u_stokes, self.v_stokes)


class DriftSimulationConfig(BaseModel):
    """Numerical parameters and environmental leeway coefficients for drift simulation."""

    start_time: datetime = Field(..., description="Simulation initial UTC timestamp")
    duration_hours: float = Field(default=24.0, gt=0.0, le=168.0, description="Simulation forecast duration in hours")
    timestep_seconds: int = Field(default=600, ge=60, le=3600, description="Numerical time step in seconds (e.g. 600s = 10 min)")
    integration_method: IntegrationMethodEnum = Field(
        default=IntegrationMethodEnum.RK2,
        description="Numerical integration method (EULER, RK2, or RK4)",
    )
    particle_count: int = Field(default=100, ge=1, le=5000, description="Number of Monte Carlo Lagrangian particles")
    horizontal_diffusivity_m2s: float = Field(
        default=2.0,
        ge=0.0,
        le=100.0,
        description="Horizontal turbulent diffusion coefficient D_h in m^2/s",
    )
    wind_leeway_factor: float = Field(
        default=0.03,
        ge=0.0,
        le=0.10,
        description="Wind leeway factor alpha_wind (typically 0.030 for oil slicks)",
    )
    leeway_deflection_deg: float = Field(
        default=5.0,
        ge=-45.0,
        le=45.0,
        description="Coriolis leeway deflection angle in degrees (+5 deg in NH, -5 deg in SH)",
    )
    stokes_factor: float = Field(
        default=0.012,
        ge=0.0,
        le=0.05,
        description="Empirical Stokes drift factor relative to wind speed (typically ~0.012)",
    )
    enable_diffusion: bool = Field(
        default=True,
        description="Enable stochastic random-walk diffusion (forward only; disabled in backward simulations)",
    )
    random_seed: Optional[int] = Field(
        default=42,
        description="Deterministic seed for reproducible Monte Carlo random-walk diffusion",
    )


class ParticleState(BaseModel):
    """State of an individual Lagrangian particle at a discrete time step."""

    particle_id: int = Field(..., ge=0, description="Unique particle index within ensemble")
    location: GeoPoint = Field(..., description="Current geographic position")
    time: datetime = Field(..., description="Current valid timestamp")
    age_seconds: float = Field(default=0.0, ge=0.0, description="Elapsed simulation time in seconds")
    status: ParticleStatusEnum = Field(default=ParticleStatusEnum.ACTIVE, description="Particle operational status")


class TrajectoryStep(BaseModel):
    """Synchronized ensemble statistics and environmental forcing at a discrete simulation step."""

    timestamp: datetime = Field(..., description="UTC valid timestamp of trajectory step")
    elapsed_seconds: float = Field(..., ge=0.0, description="Elapsed duration from simulation start in seconds")
    centroid: GeoPoint = Field(..., description="Mean center of active particle ensemble")
    uncertainty_radius_m: float = Field(
        ...,
        ge=0.0,
        description="1-sigma circular uncertainty radius representing ensemble spread or diffusion in meters",
    )
    current_u_mps: float = Field(default=0.0, description="Ambient eastward ocean current velocity in m/s")
    current_v_mps: float = Field(default=0.0, description="Ambient northward ocean current velocity in m/s")
    wind_u_mps: float = Field(default=0.0, description="Ambient eastward 10m wind velocity in m/s")
    wind_v_mps: float = Field(default=0.0, description="Ambient northward 10m wind velocity in m/s")
    active_particle_count: int = Field(default=1, ge=0, description="Number of particles actively advecting")


class DriftTrajectory(BaseModel):
    """Complete time-series trajectory produced by forward or backward numerical advection."""

    trajectory_id: str = Field(..., description="Unique trajectory run identifier")
    spill_id: str = Field(..., description="Associated oil spill polygon or detection identifier")
    direction: str = Field(default="FORWARD", description="Simulation direction: 'FORWARD' or 'BACKWARD'")
    steps: List[TrajectoryStep] = Field(default_factory=list, description="Chronological sequence of trajectory steps")
    particle_paths: Optional[List[List[GeoPoint]]] = Field(
        default=None,
        description="Optional individual particle track paths for detailed visualization",
    )
    fallback_synthetic_used: bool = Field(
        default=False,
        description="True if offline synthetic current grid was used due to missing/disjoint real CMEMS observations",
    )
    data_source: str = Field(
        default="CMEMS_HYDRODYNAMIC_FIELD",
        description="Underlying hydrodynamic current field source identifier",
    )
    is_synthetic: bool = Field(default=True, description="Flag indicating synthetic demonstration provenance")
    provenance: str = Field(default="SYNTHETIC_SIMULATION", description="Provenance classification tag")
    disclaimer: str = Field(
        default=(
            "ACADEMIC PROTOTYPE NOTICE: Numerical trajectory simulation for decision support demonstration. "
            "Not certified for operational search-and-rescue or maritime law enforcement."
        ),
        description="Scientific and regulatory scope disclaimer",
    )

    @property
    def total_steps(self) -> int:
        """Total number of simulation steps recorded."""
        return len(self.steps)

    @property
    def final_location(self) -> Optional[GeoPoint]:
        """Final predicted centroid location of trajectory."""
        return self.steps[-1].centroid if self.steps else None

    def to_geojson_feature(self) -> Dict[str, Any]:
        """Convert trajectory centroid line into an RFC 7946 GeoJSON LineString Feature for web maps.

        Coordinates are formatted as [longitude, latitude] arrays.
        Properties include timestamp array, uncertainty radiuses, and provenance tags for the UI time-slider.
        """
        coords = [[round(step.centroid.lon, 6), round(step.centroid.lat, 6)] for step in self.steps]
        timestamps = [step.timestamp.isoformat() for step in self.steps]
        uncertainties = [round(step.uncertainty_radius_m, 2) for step in self.steps]

        return {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": coords,
            },
            "properties": {
                "trajectory_id": self.trajectory_id,
                "spill_id": self.spill_id,
                "direction": self.direction,
                "total_steps": len(self.steps),
                "timestamps": timestamps,
                "uncertainty_radiuses_m": uncertainties,
                "data_source": self.data_source,
                "fallback_synthetic_used": self.fallback_synthetic_used,
                "is_synthetic": self.is_synthetic,
                "provenance": self.provenance,
                "disclaimer": self.disclaimer,
            },
        }


class OriginZoneSlice(BaseModel):
    """Discrete snapshot of a reconstructed possible source-origin region at a specific lookback horizon."""

    lookback_hours: float = Field(..., ge=0.0, description="Elapsed lookback time in hours (e.g. 1.0, 2.0, 6.0, 12.0, 24.0)")
    timestamp: datetime = Field(..., description="UTC valid timestamp of possible origin snapshot (T_sar - lookback)")
    centroid: GeoPoint = Field(..., description="Reconstructed possible source-origin centroid coordinate")
    uncertainty_radius_m: float = Field(..., ge=0.0, description="Probable origin uncertainty radius sigma_origin in meters")
    boundary_polygon_coords: Optional[List[List[float]]] = Field(
        default=None,
        description="GeoJSON polygon ring coordinates [[lon, lat], ...] enclosing the possible release corridor",
    )
    label: str = Field(
        default="POSSIBLE_SOURCE_ORIGIN_REGION",
        description="Strict oceanographic designation; never 'VERIFIED_LOCATION'",
    )

    def to_geojson_feature(self) -> Dict[str, Any]:
        """Convert origin slice into an RFC 7946 GeoJSON Polygon Feature."""
        coords = self.boundary_polygon_coords or []
        # Ensure closed ring
        if coords and coords[0] != coords[-1]:
            coords = list(coords) + [coords[0]]

        return {
            "type": "Feature",
            "geometry": {
                "type": "Polygon",
                "coordinates": [coords] if coords else [],
            },
            "properties": {
                "lookback_hours": self.lookback_hours,
                "timestamp": self.timestamp.isoformat(),
                "centroid": {"lat": self.centroid.lat, "lon": self.centroid.lon},
                "uncertainty_radius_m": self.uncertainty_radius_m,
                "label": self.label,
            },
        }


class BackwardSimulationResult(BaseModel):
    """Aggregate result container for deterministic backward trajectory simulation and source origin reconstruction."""

    spill_id: str = Field(..., description="Associated detected oil spill identifier")
    detection_time: datetime = Field(..., description="SAR scene acquisition timestamp (time of radar observation)")
    lookback_hours: float = Field(..., gt=0.0, description="Total simulation lookback horizon in hours")
    trajectory: DriftTrajectory = Field(..., description="Deterministic reverse-time drift trajectory")
    origin_zones: List[OriginZoneSlice] = Field(
        default_factory=list,
        description="Discrete time slices of possible source-origin uncertainty zones",
    )
    initial_slick_radius_m: float = Field(
        ...,
        ge=0.0,
        description="Initial detected slick footprint equivalent radius sigma_0 in meters",
    )
    effective_diffusivity_m2s: float = Field(
        default=2.0,
        ge=0.0,
        description="Effective turbulent dispersion coefficient D_eff in m^2/s used for origin-cone growth",
    )
    fallback_synthetic_used: bool = Field(
        default=False,
        description="True if offline synthetic current grid was generated due to missing/disjoint real CMEMS observations",
    )
    data_source: str = Field(
        default="CMEMS_HYDRODYNAMIC_FIELD",
        description="Hydrodynamic current field source identifier",
    )
    is_synthetic: bool = Field(default=True, description="Flag indicating synthetic demonstration provenance")
    provenance: str = Field(default="SYNTHETIC_SIMULATION", description="Provenance metadata string")
    disclaimer: str = Field(
        default=(
            "SCIENTIFIC NOTICE: Reconstructed positions represent mathematically projected possible source-origin regions "
            "based on deterministic numerical advection. They do not constitute verified historical locations or evidence "
            "of deliberate discharge. Time-reversal of chaotic hydrodynamic fields cannot recover unobserved sub-grid turbulence."
        ),
        description="Oceanographic limitations and presumption of innocence notice",
    )

    def get_origin_at_lookback(self, hours: float) -> Optional[OriginZoneSlice]:
        """Find the origin zone slice closest to the requested lookback duration in hours."""
        if not self.origin_zones:
            return None
        return min(self.origin_zones, key=lambda z: abs(z.lookback_hours - hours))

    def to_geojson_feature_collection(self) -> Dict[str, Any]:
        """Export backward trajectory and origin zone slices as an RFC 7946 FeatureCollection."""
        features = [self.trajectory.to_geojson_feature()]
        for zone in self.origin_zones:
            features.append(zone.to_geojson_feature())

        return {
            "type": "FeatureCollection",
            "features": features,
            "properties": {
                "spill_id": self.spill_id,
                "detection_time": self.detection_time.isoformat(),
                "lookback_hours": self.lookback_hours,
                "initial_slick_radius_m": self.initial_slick_radius_m,
                "fallback_synthetic_used": self.fallback_synthetic_used,
                "data_source": self.data_source,
                "is_synthetic": self.is_synthetic,
                "provenance": self.provenance,
                "disclaimer": self.disclaimer,
            },
        }

