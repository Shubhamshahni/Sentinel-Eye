"""Pydantic schemas for SAR oil spill and vessel detection requests and responses."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.app.schemas.common_schema import ProvenanceResponse


class DetectionRunRequest(BaseModel):
    """Parameters for initiating or querying SAR oil spill and vessel detection."""

    scene_id: str = Field(
        ...,
        description="Canonical scenario key or full scene identifier (e.g. strait_of_malacca_spill)",
        examples=["strait_of_malacca_spill", "coastal_patrol"],
    )
    force_recompute: bool = Field(
        default=False,
        description="If True, bypasses pre-computed detection caches and runs full detector pipeline",
    )
    sensitivity: Optional[str] = Field(
        default="standard",
        description="Detector sensitivity preset ('low', 'standard', 'high')",
    )
    proximity_threshold_km: float = Field(
        default=5.0,
        ge=0.1,
        le=50.0,
        description="Spatial proximity distance in kilometers for flagging vessels near slick centroids",
    )


class OilSpillSummary(BaseModel):
    """Structured summary of a detected marine oil slick candidate."""

    spill_id: str = Field(..., description="Unique slick detection identifier")
    confidence: float = Field(..., description="Detection confidence score between 0.0 and 1.0")
    area_sq_km: float = Field(..., description="Surface area of oil slick in square kilometers")
    perimeter_km: Optional[float] = Field(default=None, description="Perimeter length in kilometers")
    mean_damping_db: float = Field(..., description="Mean radar backscatter damping ratio in dB")
    max_damping_db: Optional[float] = Field(default=None, description="Peak radar backscatter damping ratio in dB")
    orientation_deg: Optional[float] = Field(default=None, description="Principal axis orientation angle in degrees")
    is_look_alike: bool = Field(..., description="True if marked as biogenic or low-wind look-alike suspect")
    classification: str = Field(..., description="Classification category descriptor")
    centroid_lat: Optional[float] = Field(default=None, description="Centroid WGS84 latitude")
    centroid_lon: Optional[float] = Field(default=None, description="Centroid WGS84 longitude")


class VesselTargetSummary(BaseModel):
    """Structured summary of a detected maritime vessel target."""

    vessel_id: str = Field(..., description="Unique vessel target identifier")
    lat: float = Field(..., description="Target center WGS84 latitude")
    lon: float = Field(..., description="Target center WGS84 longitude")
    estimated_length_m: Optional[float] = Field(default=None, description="Estimated vessel length in meters")
    estimated_width_m: Optional[float] = Field(default=None, description="Estimated vessel beam/width in meters")
    heading_deg: Optional[float] = Field(default=None, description="Estimated vessel heading in degrees")
    confidence: float = Field(..., description="Target detection confidence score between 0.0 and 1.0")


class DetectionSummaryResponse(BaseModel):
    """Response payload summarizing oil spill and vessel detection results."""

    scene_id: str = Field(..., description="Unique SAR Granule Identifier")
    scenario_key: str = Field(..., description="Canonical scenario key")
    spill_count: int = Field(..., description="Total number of oil spill detections")
    total_spill_area_sq_km: float = Field(..., description="Total combined oil slick area in km²")
    vessel_count: int = Field(..., description="Total number of detected vessels")
    execution_time_ms: float = Field(..., description="Pipeline execution or cache retrieval duration in milliseconds")
    cached_result_used: bool = Field(..., description="True if result was loaded from pre-computed cache")
    spills: List[OilSpillSummary] = Field(default_factory=list, description="List of detected oil slicks")
    vessels: List[VesselTargetSummary] = Field(default_factory=list, description="List of detected vessel targets")
    overlay_url: str = Field(..., description="URL endpoint to stream false-color detection overlay PNG")
    geojson_url: str = Field(..., description="URL endpoint to stream RFC 7946 GeoJSON detection features")
    provenance: ProvenanceResponse = Field(
        default_factory=ProvenanceResponse,
        description="Certification of synthetic simulation origin",
    )
