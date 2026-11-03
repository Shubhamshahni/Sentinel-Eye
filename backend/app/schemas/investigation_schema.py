"""Pydantic schemas for unified maritime surveillance investigations."""

from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field

from backend.app.schemas.common_schema import (
    ProvenanceResponse,
    STANDARD_SYNTHETIC_DISCLAIMER,
)


class InvestigationCreateRequest(BaseModel):
    """Parameters for running an end-to-end maritime surveillance investigation."""

    scene_id: str = Field(
        default="strait_of_malacca_spill",
        description="Canonical scenario key or scene identifier (e.g. strait_of_malacca_spill, coastal_patrol)",
    )
    investigation_id: Optional[str] = Field(
        default=None,
        description="Optional custom identifier for the investigation (auto-generated if omitted)",
    )
    title: Optional[str] = Field(
        default=None,
        description="Human-readable title describing the surveillance case",
    )
    wind_speed_mps: float = Field(
        default=5.0,
        ge=0.0,
        le=40.0,
        description="Meteorological 10m wind speed in meters per second for leeway drift",
    )
    wind_dir_deg: float = Field(
        default=240.0,
        ge=0.0,
        le=360.0,
        description="Meteorological wind direction in degrees (origin angle, direction wind is blowing from)",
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
    overwrite: bool = Field(
        default=False,
        description="If True, allows replacing an existing investigation with the same identifier",
    )


class InvestigationSummaryItem(BaseModel):
    """Summary record of a persisted investigation."""

    id: str = Field(..., description="Unique investigation identifier")
    scene_id: str = Field(..., description="SAR scene or scenario identifier")
    title: str = Field(..., description="Investigation descriptive title")
    created_at: str = Field(..., description="UTC ISO8601 creation timestamp")
    status: str = Field(..., description="Status string ('COMPLETED', 'FAILED', 'PROCESSING')")
    spills_count: int = Field(default=0, description="Number of detected oil slicks")
    vessels_count: int = Field(default=0, description="Number of detected vessel targets")
    dark_vessels_count: int = Field(default=0, description="Number of uncooperative / dark vessels identified")
    top_candidate_mmsi: Optional[Union[str, int]] = Field(
        default=None, description="Matched MMSI of highest-priority polluter candidate"
    )
    top_candidate_name: Optional[str] = Field(
        default=None, description="Vessel name of highest-priority polluter candidate"
    )
    top_candidate_score: Optional[float] = Field(
        default=None, description="Combined priority score of top candidate (0-100)"
    )
    error_message: Optional[str] = Field(
        default=None, description="Error diagnostics if investigation status is FAILED"
    )
    is_synthetic: bool = Field(default=True, description="Certification of synthetic simulation data origin")


class InvestigationListResponse(BaseModel):
    """Paginated listing of persisted maritime surveillance investigations."""

    investigations: List[InvestigationSummaryItem] = Field(..., description="List of investigation records")
    total: int = Field(..., description="Total number of matching investigation records")
    limit: int = Field(..., description="Pagination limit")
    offset: int = Field(..., description="Pagination offset")
    provenance: ProvenanceResponse = Field(
        default_factory=ProvenanceResponse,
        description="Certification of synthetic simulation origin",
    )


class InvestigationDetailResponse(BaseModel):
    """Detailed composite payload of a published investigation bundle."""

    id: str = Field(..., description="Unique investigation identifier")
    scene_id: str = Field(..., description="SAR scene granule identifier")
    scenario_key: str = Field(..., description="Canonical scenario key")
    title: str = Field(..., description="Investigation title")
    created_at: str = Field(..., description="UTC ISO8601 timestamp")
    status: str = Field(..., description="Investigation lifecycle status")
    execution_time_ms: float = Field(..., description="Total pipeline execution duration in milliseconds")
    summary: Dict[str, Any] = Field(..., description="Summary metrics including slick and vessel counts")
    available_layers: List[str] = Field(..., description="List of downloadable GeoJSON layer names")
    available_images: List[str] = Field(..., description="List of downloadable preview and overlay image names")
    pdf_ready_data: Dict[str, Any] = Field(..., description="Tabular datasets, parameters, and image references for Phase 8 PDF evidence report")
    is_synthetic: bool = Field(default=True, description="Flag indicating synthetic demonstration origin")
    provenance: str = Field(default="SYNTHETIC_SIMULATION", description="Data provenance string")
    disclaimer: str = Field(default=STANDARD_SYNTHETIC_DISCLAIMER, description="Presumption of innocence disclaimer")
