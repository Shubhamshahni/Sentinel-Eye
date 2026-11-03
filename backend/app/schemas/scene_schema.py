"""Pydantic schemas for SAR scenario catalog and scene inspection."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.app.schemas.common_schema import ProvenanceResponse


class SceneBoundingBox(BaseModel):
    """Geographic bounding box for a SAR scene."""

    min_lat: float = Field(..., description="Southern latitude boundary")
    min_lon: float = Field(..., description="Western longitude boundary")
    max_lat: float = Field(..., description="Northern latitude boundary")
    max_lon: float = Field(..., description="Eastern longitude boundary")


class SceneSummary(BaseModel):
    """Summary descriptive metadata for a canonical SAR surveillance scenario."""

    scenario_key: str = Field(..., description="Directory and scenario key (e.g. strait_of_malacca_spill)")
    scene_id: str = Field(..., description="Unique SAR Granule Identifier")
    name: str = Field(..., description="Human-readable scenario display title")
    center_lat: float = Field(..., description="Scene center latitude in WGS84")
    center_lon: float = Field(..., description="Scene center longitude in WGS84")
    dimensions: List[int] = Field(..., description="Grid dimension [rows, cols] (e.g. [512, 512])")
    pixel_spacing_m: float = Field(..., description="Pixel spacing resolution in meters")
    sea_state: str = Field(..., description="Simulated sea state descriptor")
    has_land: bool = Field(..., description="Flag indicating presence of coastline or landmass")
    preview_available: bool = Field(default=True, description="True if preview PNG is present")
    ard_materialized: bool = Field(default=True, description="True if calibrated ARD bands.npz exists")
    preview_endpoint: str = Field(..., description="API endpoint to fetch preview image")


class SceneListResponse(BaseModel):
    """Response payload for catalog listing of available SAR surveillance scenes."""

    scenes: List[SceneSummary] = Field(..., description="List of canonical SAR scenarios")
    total: int = Field(..., description="Total count of available scenarios")
    provenance: ProvenanceResponse = Field(
        default_factory=ProvenanceResponse,
        description="Certification of synthetic simulation origin",
    )


class SceneDetailResponse(BaseModel):
    """Detailed metadata for a specific SAR surveillance scenario."""

    scenario_key: str = Field(..., description="Directory and scenario key")
    scene_id: str = Field(..., description="Unique SAR Granule Identifier")
    name: str = Field(..., description="Human-readable scenario display title")
    center_lat: float = Field(..., description="Scene center latitude in WGS84")
    center_lon: float = Field(..., description="Scene center longitude in WGS84")
    dimensions: List[int] = Field(..., description="Grid dimension [rows, cols]")
    pixel_spacing_m: float = Field(..., description="Pixel spacing in meters")
    sea_state: str = Field(..., description="Simulated sea state descriptor")
    has_land: bool = Field(..., description="Flag indicating presence of coastline or landmass")
    preview_available: bool = Field(default=True, description="True if preview PNG is present")
    ard_materialized: bool = Field(default=True, description="True if calibrated ARD bands.npz exists")
    preview_endpoint: str = Field(..., description="API endpoint to fetch preview image")
    bbox: SceneBoundingBox = Field(..., description="Estimated geographic bounding box")
    acquisition_time: Optional[str] = Field(default=None, description="UTC ISO8601 acquisition timestamp")
    satellite: str = Field(default="Sentinel-1", description="Satellite constellation identifier")
    mode: str = Field(default="IW GRDH", description="Sensor beam and product mode")
    polarization: str = Field(default="VV / VH", description="Available polarimetric channels")
    provenance: ProvenanceResponse = Field(
        default_factory=ProvenanceResponse,
        description="Certification of synthetic simulation origin",
    )
