"""SAR data contracts and metadata representations."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.contracts.types import BoundingBox, PolarizationEnum


class SARProductType(str, Enum):
    """Sentinel-1 Synthetic Aperture Radar product level types."""

    GRD = "GRD"  # Ground Range Detected
    SLC = "SLC"  # Single Look Complex


class SARSceneMetadata(BaseModel):
    """Metadata container for a Sentinel-1 SAR acquisition scene."""

    scene_id: str = Field(..., description="Unique Sentinel-1 scene identifier or granule name")
    acquisition_time: datetime = Field(..., description="UTC acquisition timestamp of the radar observation")
    sensor_mode: str = Field(default="IW", description="Sensor imaging mode (IW, EW, SM, WV)")
    polarizations: List[PolarizationEnum] = Field(..., min_length=1, description="List of radar polarizations (e.g., [VV, VH])")
    product_type: SARProductType = Field(default=SARProductType.GRD, description="SAR product processing type")
    footprint: Dict[str, Any] = Field(..., description="GeoJSON geometry describing scene boundary")
    pixel_spacing: float = Field(..., gt=0.0, description="Nominal ground pixel resolution in meters")
    calibration_constant: Optional[float] = Field(default=None, description="Absolute radiometric calibration factor")
    pass_direction: Optional[str] = Field(default=None, description="Satellite pass direction ('ASCENDING' or 'DESCENDING')")
    orbit_number: Optional[int] = Field(default=None, ge=0, description="Absolute or relative satellite orbit number")

    @field_validator("scene_id")
    @classmethod
    def validate_scene_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("scene_id cannot be empty")
        return v

    @field_validator("footprint")
    @classmethod
    def validate_footprint(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        if "type" not in v or "coordinates" not in v:
            raise ValueError("footprint must be a valid GeoJSON geometry dictionary with 'type' and 'coordinates'")
        return v


class SARTile(BaseModel):
    """Representation of an individual SAR raster tile or image chip."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    z: int = Field(..., ge=0, description="Zoom level index")
    x: int = Field(..., ge=0, description="Tile X coordinate column")
    y: int = Field(..., ge=0, description="Tile Y coordinate row")
    bbox: BoundingBox = Field(..., description="Geographic bounding box covered by this tile")
    shape: Tuple[int, int] = Field(..., description="Tile matrix dimensions (height, width)")
    dtype: str = Field(default="float32", description="Pixel data type")
    data: Optional[Any] = Field(default=None, description="In-memory raster data matrix or patch")
