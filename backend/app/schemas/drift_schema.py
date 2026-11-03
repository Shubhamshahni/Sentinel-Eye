"""Pydantic schemas for ocean drift simulation requests and responses."""

from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field

from backend.app.schemas.common_schema import ProvenanceResponse


class DriftRunRequest(BaseModel):
    """Parameters for running or querying hydrodynamic Lagrangian drift simulation."""

    scene_id: str = Field(
        ...,
        description="Canonical scenario key or full scene identifier",
        examples=["strait_of_malacca_spill", "coastal_patrol"],
    )
    force_recompute: bool = Field(
        default=False,
        description="If True, bypasses pre-computed drift caches and executes numerical advection",
    )
    lookback_hours: float = Field(
        default=4.0,
        ge=0.5,
        le=48.0,
        description="Duration in hours for backward-in-time source origin reconstruction",
    )
    forecast_hours: float = Field(
        default=12.0,
        ge=1.0,
        le=72.0,
        description="Duration in hours for forward-in-time Lagrangian slick spread forecasting",
    )
    wind_speed_mps: float = Field(
        default=5.0,
        ge=0.0,
        le=40.0,
        description="Meteorological 10m wind speed in meters per second for wind leeway",
    )
    wind_dir_deg: float = Field(
        default=240.0,
        ge=0.0,
        le=360.0,
        description="Meteorological wind direction in degrees (origin angle, direction wind is blowing from)",
    )
    num_particles: int = Field(
        default=50,
        ge=10,
        le=500,
        description="Number of Lagrangian numerical tracer particles to advect",
    )


class VesselCompatibilitySummary(BaseModel):
    """Hydrodynamic drift compatibility metrics for candidate polluting vessel."""

    vessel_id: str = Field(..., description="Unique vessel target identifier")
    mmsi: Optional[Union[str, int]] = Field(default=None, description="Matched AIS Maritime Mobile Service Identity")
    vessel_name: Optional[str] = Field(default=None, description="Vessel name or 'UNKNOWN'")
    cpa_distance_km: Optional[float] = Field(default=None, description="Closest Point of Approach distance in km")
    joint_uncertainty_km: Optional[float] = Field(default=None, description="Combined 1-sigma uncertainty radius in km")
    normalized_uncertainty_ratio: Optional[float] = Field(
        default=None, description="Normalized CPA uncertainty ratio (CPA / joint_uncertainty)"
    )
    drift_compatibility_score: Optional[float] = Field(
        default=None, description="Hydrodynamic backtrack compatibility score (0-100)"
    )
    compatibility_tier: str = Field(
        default="UNKNOWN",
        description="Hydrodynamic compatibility tier ('STRONG_COMPATIBILITY', 'PLAUSIBLE', 'LOW_PROBABILITY', 'RULED_OUT')",
    )
    suspicion_priority_score: Optional[float] = Field(
        default=None, description="Instantaneous AIS suspicion score (0-100)"
    )
    combined_priority_score: Optional[float] = Field(
        default=None, description="Combined investigative priority score (0-100)"
    )


class DriftSummaryResponse(BaseModel):
    """Response payload summarizing ocean drift simulation results."""

    simulation_id: str = Field(..., description="Unique simulation session ID")
    scene_id: str = Field(..., description="Unique SAR Granule Identifier")
    scenario_key: str = Field(..., description="Canonical scenario key")
    spill_id: Optional[str] = Field(default=None, description="Primary oil spill identifier simulated")
    forward_steps: int = Field(..., description="Number of forward trajectory timesteps computed")
    backward_origin_zones_count: int = Field(..., description="Number of backward backtrack origin timesteps/zones")
    execution_time_ms: float = Field(..., description="Simulation execution or cache retrieval duration in milliseconds")
    cached_result_used: bool = Field(..., description="True if result was loaded from pre-computed cache")
    top_candidate: Optional[VesselCompatibilitySummary] = Field(
        default=None, description="Highest combined-priority candidate vessel"
    )
    ranked_candidates: List[VesselCompatibilitySummary] = Field(
        default_factory=list, description="Ranked candidate polluters ordered by combined score"
    )
    geojson_trajectories_url: str = Field(..., description="URL endpoint to stream forward & backward drift GeoJSON")
    geojson_compatibility_url: str = Field(..., description="URL endpoint to stream vessel backtrack compatibility GeoJSON")
    provenance: ProvenanceResponse = Field(
        default_factory=ProvenanceResponse,
        description="Certification of synthetic simulation origin",
    )
