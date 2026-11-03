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
    ARD = "ARD"  # Analysis Ready Data


class ARDMetadata(BaseModel):
    """Metadata contract for an Analysis-Ready Data (ARD) SAR product."""

    scene_id: str = Field(..., description="Unique SAR granule or ARD identifier")
    acquisition_time: datetime = Field(..., description="UTC acquisition timestamp")
    crs: str = Field(default="EPSG:4326", description="Coordinate Reference System")
    bbox: BoundingBox = Field(..., description="Geographic bounding box")
    shape: Tuple[int, int] = Field(..., description="Raster dimensions (height, width)")
    pixel_spacing: float = Field(default=10.0, gt=0.0, description="Spatial resolution in meters")
    band_names: List[str] = Field(default_factory=list, description="Available raster bands")
    band_stats: Dict[str, Dict[str, float]] = Field(default_factory=dict, description="Summary statistics per band")
    is_simulated: bool = Field(default=True, description="Flag indicating synthetic or operational data")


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
    is_simulated: bool = Field(default=False, description="Flag indicating simulated/synthetic radar data")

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


# ============================================================================
# Synthetic SAR Configuration & Ground Truth Contracts (Phase 2)
# ============================================================================


class VesselFeatureConfig(BaseModel):
    """Configuration for an injected synthetic vessel target."""

    row: int = Field(..., ge=0, description="Row index of vessel center")
    col: int = Field(..., ge=0, description="Column index of vessel center")
    length_m: float = Field(default=50.0, gt=0.0, description="Estimated length in meters")
    beam_m: float = Field(default=10.0, gt=0.0, description="Estimated width/beam in meters")
    heading_deg: float = Field(default=0.0, ge=0.0, lt=360.0, description="Heading in degrees from true North [0, 360)")
    rcs_multiplier: float = Field(default=20.0, gt=0.0, description="Radar Cross Section multiplier above background clutter")


class OilSlickFeatureConfig(BaseModel):
    """Configuration for an injected synthetic oil slick or look-alike patch."""

    row: int = Field(..., ge=0, description="Row index of slick center")
    col: int = Field(..., ge=0, description="Column index of slick center")
    major_axis_px: int = Field(default=30, gt=0, description="Major semi-axis in pixels")
    minor_axis_px: int = Field(default=15, gt=0, description="Minor semi-axis in pixels")
    rotation_deg: float = Field(default=0.0, ge=0.0, lt=360.0, description="Orientation angle in degrees [0, 360)")
    damping_ratio_db: float = Field(default=10.0, ge=3.0, le=25.0, description="Capillary wave damping in dB below clutter")
    is_look_alike: bool = Field(default=False, description="True if simulated feature is a biogenic/low-wind look-alike")


class SyntheticSceneConfig(BaseModel):
    """Specification parameters for generating a realistic synthetic SAR scene."""

    scene_id: str = Field(default="SYNTHETIC_S1_IW_GRDH_SCENE", description="Synthetic granule identifier")
    dimensions: Tuple[int, int] = Field(default=(512, 512), description="Raster matrix shape (height, width)")
    pixel_spacing: float = Field(default=10.0, gt=0.0, description="Ground sampling distance in meters")
    center_lat: float = Field(default=1.25, ge=-90.0, le=90.0, description="Geographic center latitude (WGS-84)")
    center_lon: float = Field(default=103.85, ge=-180.0, le=180.0, description="Geographic center longitude (WGS-84)")
    sea_state: str = Field(default="moderate", pattern="^(calm|moderate|rough)$", description="Sea surface clutter state")
    vessels: List[VesselFeatureConfig] = Field(default_factory=list, description="List of simulated vessel targets")
    slicks: List[OilSlickFeatureConfig] = Field(default_factory=list, description="List of simulated oil slicks")
    has_land: bool = Field(default=False, description="Whether to include a simulated coastal land boundary")
    seed: int = Field(default=42, description="Deterministic random seed")


class SyntheticGroundTruth(BaseModel):
    """Deterministic ground truth annotations paired with a synthetic SAR scene."""

    scene_id: str = Field(..., description="Referenced scene ID")
    vessel_targets: List[Dict[str, Any]] = Field(default_factory=list, description="Ground truth vessel annotations")
    oil_slicks: List[Dict[str, Any]] = Field(default_factory=list, description="Ground truth oil slick annotations")
    has_land: bool = Field(default=False, description="Whether land is present in scene")
    is_simulated: bool = Field(default=True, description="Flag indicating simulated/synthetic ground truth")
    simulation_disclaimer: str = Field(
        default="SYNTHETIC GROUND TRUTH: Annotations generated synthetically for training and validation.",
        description="Explicit simulation disclaimer",
    )


class SyntheticRawSARScene(BaseModel):
    """Container for generated raw linear backscatter rasters and metadata."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    metadata: SARSceneMetadata = Field(..., description="SAR scene metadata")
    vv_intensity: Any = Field(..., description="2D NumPy array of linear backscatter sigma0 VV (float32)")
    vh_intensity: Any = Field(..., description="2D NumPy array of linear backscatter sigma0 VH (float32)")
    land_mask: Optional[Any] = Field(default=None, description="Optional 2D NumPy boolean array (True = land)")
    ground_truth: SyntheticGroundTruth = Field(..., description="Deterministic ground-truth annotations")

    @property
    def shape(self) -> Tuple[int, int]:
        """Return dimensions (height, width) of the raster."""
        return self.vv_intensity.shape  # type: ignore[no-any-return]

    @property
    def pixel_spacing(self) -> float:
        """Return spatial pixel spacing in meters."""
        return self.metadata.pixel_spacing
