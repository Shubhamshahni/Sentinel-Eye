"""Future-proofing data contracts for AI detections and dark vessel correlation."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field, field_validator

from core.contracts.ais_contract import AISRecord
from core.contracts.types import GeoPoint


class OilSpillSeverityEnum(str, Enum):
    """Categorical severity levels for marine oil spill detections."""

    HEAVY = "HEAVY"                      # Thick crude oil discharge, extreme capillary wave damping (>= 9 dB)
    MODERATE = "MODERATE"                # Standard mineral/refined oil slick (6 - 9 dB damping)
    LIGHT_SHEEN = "LIGHT_SHEEN"          # Thin hydrocarbon sheen (4 - 6 dB damping)
    LOOK_ALIKE_SUSPECT = "LOOK_ALIKE_SUSPECT"  # Biogenic film / low-wind calm area (< 5.5 dB damping)
    UNCERTAIN = "UNCERTAIN"              # Marginal contrast or ambiguous polarimetric signature


class VesselDetection(BaseModel):
    """Deep learning and radar vessel candidate detection from SAR imagery."""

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

    # Extended physical & explainability attributes (Plan 03-02)
    center_pixel: Optional[Tuple[float, float]] = Field(
        default=None,
        description="Sub-pixel centroid coordinates (row, col)",
    )
    estimated_heading_deg: Optional[float] = Field(
        default=None,
        ge=0.0,
        lt=360.0,
        description="Estimated vessel orientation in degrees [0, 360) from North",
    )
    peak_vv_db: Optional[float] = Field(
        default=None,
        description="Peak backscatter in co-pol VV channel in dB",
    )
    peak_vh_db: Optional[float] = Field(
        default=None,
        description="Peak backscatter in cross-pol VH channel in dB",
    )
    rcs_contrast_db: Optional[float] = Field(
        default=None,
        description="RCS contrast elevation above ambient ocean clutter in dB",
    )
    pixel_count: int = Field(
        default=1,
        ge=1,
        description="Number of connected pixels belonging to target cluster",
    )
    detection_time: Optional[datetime] = Field(
        default=None,
        description="UTC observation timestamp of detected vessel",
    )
    explainability_flags: List[str] = Field(
        default_factory=list,
        description="List of physical reasoning criteria justifying detection and confidence",
    )
    is_simulated_ground_truth: bool = Field(
        default=False,
        description="Flag explicitly distinguishing algorithmic detections (False) from ground truth (True)",
    )

    @field_validator("detection_id")
    @classmethod
    def validate_detection_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("detection_id cannot be empty")
        return v


class VesselDetectionResult(BaseModel):
    """Aggregate result container for vessel target detection on a SAR scene."""

    scene_id: str = Field(..., description="Source SAR scene granule identifier")
    vessels: List[VesselDetection] = Field(default_factory=list, description="List of detected vessel targets")
    total_vessels_detected: int = Field(default=0, ge=0, description="Total count of detected vessels")
    execution_time_ms: float = Field(default=0.0, ge=0.0, description="Pipeline processing latency in milliseconds")
    algorithm_name: str = Field(
        default="Adaptive-DualPol-CFAR-Detector",
        description="Name of the vessel detection algorithm employed",
    )
    ocean_clutter_stats: Dict[str, float] = Field(
        default_factory=dict,
        description="Estimated ambient sea clutter summary statistics (mean_vv_db, mean_vh_db, etc.)",
    )
    is_simulated_ground_truth: bool = Field(
        default=False,
        description="Explicit demarcation indicating algorithmic output vs synthetic ground truth",
    )


class OilSpillPolygon(BaseModel):
    """Segmented marine oil spill or slick polygon boundary."""

    spill_id: str = Field(..., description="Unique oil spill event identifier")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Segmentation mask confidence [0.0 - 1.0]")
    geometry: Dict[str, Any] = Field(..., description="GeoJSON Polygon or MultiPolygon geometry dictionary")
    area_sq_km: float = Field(..., ge=0.0, description="Estimated slick surface area in square kilometers")
    detection_time: datetime = Field(..., description="UTC acquisition timestamp of the detected spill")
    scene_id: Optional[str] = Field(default=None, description="Source SAR scene identifier")

    # Extended physical & explainability attributes (Plan 03-01)
    centroid_geo: Optional[GeoPoint] = Field(
        default=None,
        description="WGS-84 geographic coordinate of slick center of mass",
    )
    pixel_bbox: Optional[Tuple[int, int, int, int]] = Field(
        default=None,
        description="Pixel bounding box in raster coordinates (min_row, min_col, max_row, max_col)",
    )
    mean_damping_db: Optional[float] = Field(
        default=None,
        description="Estimated average wave damping in dB below ambient ocean clutter",
    )
    max_damping_db: Optional[float] = Field(
        default=None,
        description="Peak wave damping in dB below ambient ocean clutter",
    )
    severity: str = Field(
        default="MODERATE",
        description="Severity classification: HEAVY, MODERATE, LIGHT_SHEEN, LOOK_ALIKE_SUSPECT, UNCERTAIN",
    )
    major_axis_m: Optional[float] = Field(
        default=None,
        gt=0.0,
        description="Estimated equivalent ellipse major semi-axis in meters",
    )
    minor_axis_m: Optional[float] = Field(
        default=None,
        gt=0.0,
        description="Estimated equivalent ellipse minor semi-axis in meters",
    )
    orientation_deg: Optional[float] = Field(
        default=None,
        ge=0.0,
        lt=360.0,
        description="Slick orientation angle in degrees [0, 360)",
    )
    is_look_alike_suspect: bool = Field(
        default=False,
        description="True if feature shows shallow damping or biogenic look-alike characteristics",
    )
    explainability_flags: List[str] = Field(
        default_factory=list,
        description="List of physical reasoning criteria justifying detection and confidence",
    )
    is_simulated_ground_truth: bool = Field(
        default=False,
        description="Flag explicitly distinguishing algorithmic detections (False) from ground truth (True)",
    )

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


class OilSpillDetectionResult(BaseModel):
    """Aggregate result container for oil spill segmentation on a SAR scene."""

    scene_id: str = Field(..., description="Source SAR scene granule identifier")
    spills: List[OilSpillPolygon] = Field(default_factory=list, description="List of segmented oil spill polygons")
    total_spill_area_sq_km: float = Field(default=0.0, ge=0.0, description="Total detected spill area in km²")
    execution_time_ms: float = Field(default=0.0, ge=0.0, description="Pipeline processing latency in milliseconds")
    algorithm_name: str = Field(
        default="Adaptive-Polarimetric-Segmenter",
        description="Name of the segmentation algorithm employed",
    )
    ocean_clutter_stats: Dict[str, float] = Field(
        default_factory=dict,
        description="Estimated ambient sea clutter summary statistics (mean_vv_db, std_vv_db, etc.)",
    )
    is_simulated_ground_truth: bool = Field(
        default=False,
        description="Explicit demarcation indicating algorithmic output vs synthetic ground truth",
    )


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
