"""Pydantic schemas for AIS correlation and dark vessel detection requests and responses."""

from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field

from backend.app.schemas.common_schema import ProvenanceResponse


class CorrelationRunRequest(BaseModel):
    """Parameters for initiating or querying AIS correlation for a SAR scene."""

    scene_id: str = Field(
        ...,
        description="Canonical scenario key or full scene identifier",
        examples=["strait_of_malacca_spill", "coastal_patrol"],
    )
    force_recompute: bool = Field(
        default=False,
        description="If True, bypasses pre-computed correlation caches and runs correlation engine",
    )
    coverage_status: str = Field(
        default="COVERAGE_UNAVAILABLE",
        description="AIS terrestrial/satellite station coverage status flag",
    )
    max_association_distance_m: Optional[float] = Field(
        default=None,
        ge=100.0,
        le=50000.0,
        description="Maximum spatial gating threshold in meters for vessel-track bipartite matching",
    )


class SuspicionScoreBreakdown(BaseModel):
    """Detailed multi-factor suspicion scoring breakdown."""

    proximity: float = Field(default=0.0, description="Spatial proximity to slick score (0-100)")
    alignment: float = Field(default=0.0, description="Kinematic trajectory alignment score (0-100)")
    transponder: float = Field(default=0.0, description="AIS transponder silence / spoofing penalty score (0-100)")
    capability: float = Field(default=0.0, description="Vessel type discharge capability score (0-100)")
    total_suspicion: float = Field(default=0.0, description="Weighted composite suspicion score (0-100)")


class CorrelatedVesselSummary(BaseModel):
    """Structured summary of a SAR vessel correlated with AIS telemetry."""

    vessel_id: str = Field(..., description="Unique detected vessel target ID")
    mmsi: Optional[Union[str, int]] = Field(default=None, description="Matched AIS Maritime Mobile Service Identity")
    vessel_name: Optional[str] = Field(default=None, description="Vessel name if AIS matched or 'UNKNOWN'")
    vessel_type: Optional[str] = Field(default=None, description="Vessel type classification if AIS matched")
    classification: str = Field(..., description="Target status ('CORRELATED_VESSEL' or 'DARK_VESSEL_CANDIDATE')")
    carriage_obligation: str = Field(..., description="SOLAS Chapter V carriage status")
    distance_to_spill_km: Optional[float] = Field(default=None, description="Distance to nearest spill in km")
    alignment_delta_deg: Optional[float] = Field(default=None, description="Heading alignment delta in degrees")
    scores: SuspicionScoreBreakdown = Field(default_factory=SuspicionScoreBreakdown, description="Suspicion scores")
    investigative_tier: str = Field(default="UNKNOWN", description="Priority level ('HIGH', 'MEDIUM', 'LOW', 'BENIGN')")


class CorrelationSummaryResponse(BaseModel):
    """Response payload summarizing AIS correlation results."""

    scene_id: str = Field(..., description="Unique SAR Granule Identifier")
    scenario_key: str = Field(..., description="Canonical scenario key")
    matched_vessels_count: int = Field(..., description="Number of SAR detections matched with AIS tracks")
    dark_vessels_count: int = Field(..., description="Number of uncooperative / dark vessel candidates")
    cached_result_used: bool = Field(..., description="True if result was loaded from pre-computed cache")
    execution_time_ms: float = Field(..., description="Engine execution or cache retrieval duration in milliseconds")
    top_candidate: Optional[CorrelatedVesselSummary] = Field(default=None, description="Highest-suspicion vessel candidate")
    correlated_vessels: List[CorrelatedVesselSummary] = Field(default_factory=list, description="All correlated vessels")
    geojson_url: str = Field(..., description="URL endpoint to stream correlated vessel GeoJSON layers")
    provenance: ProvenanceResponse = Field(
        default_factory=ProvenanceResponse,
        description="Certification of synthetic simulation origin",
    )
