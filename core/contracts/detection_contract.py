"""Future-proofing data contracts for AI detections and dark vessel correlation."""

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field, field_validator

from core.contracts.ais_contract import AISRecord
from core.contracts.types import GeoPoint


class VesselDetection(BaseModel):
    """Deep learning vessel candidate detection from SAR imagery."""

    detection_id: str = Field(..., description="Unique detection instance identifier")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Detection confidence probability [0.0 - 1.0]")
    bbox: Tuple[float, float, float, float] = Field(
        ...,
        description="Bounding box in image coordinates (ymin, xmin, ymax, xmax)",
    )
    location: GeoPoint = Field(..., description="Georeferenced geographic coordinate of vessel centroid")
    estimated_length_m: Optional[float] = Field(default=None, gt=0.0, description="Estimated vessel length in meters")
    estimated_width_m: Optional[float] = Field(default=None, gt=0.0, description="Estimated vessel width in meters")
    scene_id: Optional[str] = Field(default=None, description="Source SAR scene identifier")

    @field_validator("detection_id")
    @classmethod
    def validate_detection_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("detection_id cannot be empty")
        return v


class OilSpillPolygon(BaseModel):
    """Segmented marine oil spill or slick polygon boundary."""

    spill_id: str = Field(..., description="Unique oil spill event identifier")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Segmentation mask confidence [0.0 - 1.0]")
    geometry: Dict[str, Any] = Field(..., description="GeoJSON Polygon or MultiPolygon geometry dictionary")
    area_sq_km: float = Field(..., ge=0.0, description="Estimated slick surface area in square kilometers")
    detection_time: datetime = Field(..., description="UTC acquisition timestamp of the detected spill")
    scene_id: Optional[str] = Field(default=None, description="Source SAR scene identifier")

    @field_validator("spill_id")
    @classmethod
    def validate_spill_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("spill_id cannot be empty")
        return v

    @field_validator("geometry")
    @classmethod
    def validate_geometry(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        if "type" not in v or "coordinates" not in v:
            raise ValueError("geometry must be a valid GeoJSON object with 'type' and 'coordinates'")
        if v["type"] not in ["Polygon", "MultiPolygon"]:
            raise ValueError(f"geometry type must be Polygon or MultiPolygon, got {v['type']}")
        return v


class DarkVesselCandidate(BaseModel):
    """SAR vessel detection that lacks corresponding AIS broadcast telemetry (potential dark vessel)."""

    candidate_id: str = Field(..., description="Candidate event identifier")
    detection: VesselDetection = Field(..., description="Underlying SAR optical/radar detection")
    nearest_ais: Optional[AISRecord] = Field(default=None, description="Nearest spatio-temporal AIS match if any")
    distance_to_nearest_ais_km: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Distance to nearest AIS vessel in kilometers",
    )
    is_dark: bool = Field(default=True, description="True if no AIS transponder matched within search threshold")
    reasons: List[str] = Field(
        default_factory=list,
        description="Diagnostic explanations (e.g., 'No AIS broadcast within 5km and 30min window')",
    )
