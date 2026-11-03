"""SAR Preprocessing Protocol, Configuration, and Adapter Stubs.

Defines the core contracts for Sentinel-1 preprocessing, configuration specifications,
and adapter stubs for future operational Sentinel-1 SAFE archive ingestion.
"""

from enum import Enum
from typing import Any, Dict, Optional, Protocol, Tuple, runtime_checkable
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.contracts.sar_contract import SARSceneMetadata, SyntheticGroundTruth
from core.errors import ClientUnimplementedError


class SpeckleFilterType(str, Enum):
    """Supported speckle noise reduction filter algorithms."""

    LEE = "lee"
    NONE = "none"


class SARPreprocessorConfig(BaseModel):
    """Configuration parameters for the SAR preprocessing engine."""

    filter_type: SpeckleFilterType = Field(
        default=SpeckleFilterType.LEE,
        description="Speckle filtering algorithm ('lee' or 'none')",
    )
    window_size: int = Field(
        default=5,
        ge=3,
        description="Filter kernel window size (must be an odd integer >= 3)",
    )
    equivalent_looks: float = Field(
        default=4.4,
        gt=0.0,
        description="Nominal Equivalent Number of Looks (ENL) for Sentinel-1 IW GRD",
    )
    clip_db_bounds: Tuple[float, float] = Field(
        default=(-35.0, 15.0),
        description="Valid marine backscatter clipping bounds (min_dB, max_dB)",
    )
    apply_land_mask: bool = Field(
        default=True,
        description="Whether to mask out terrestrial land pixels",
    )
    apply_noise_floor: bool = Field(
        default=True,
        description="Whether to apply Sentinel-1 NESZ noise floor clipping (-24 dB VV, -29 dB VH)",
    )

    @field_validator("window_size")
    @classmethod
    def validate_window_size(cls, v: int) -> int:
        """Ensure window size is an odd integer >= 3."""
        if v % 2 == 0:
            raise ValueError(f"window_size must be an odd integer, got {v}")
        return v

    @field_validator("clip_db_bounds")
    @classmethod
    def validate_clip_bounds(cls, v: Tuple[float, float]) -> Tuple[float, float]:
        """Ensure min_dB is strictly less than max_dB."""
        if v[0] >= v[1]:
            raise ValueError(f"clip_db_bounds min ({v[0]}) must be strictly less than max ({v[1]})")
        return v


class PreprocessedSARResult(BaseModel):
    """Result container for a preprocessed multi-band SAR scene."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    metadata: SARSceneMetadata = Field(..., description="Scene metadata and spatial envelope")
    vv_filtered_linear: Any = Field(..., description="Speckle-filtered linear backscatter sigma0 VV (float32)")
    vh_filtered_linear: Any = Field(..., description="Speckle-filtered linear backscatter sigma0 VH (float32)")
    vv_db: Any = Field(..., description="Calibrated backscatter sigma0 VV in decibels (float32)")
    vh_db: Any = Field(..., description="Calibrated backscatter sigma0 VH in decibels (float32)")
    ratio_db: Any = Field(..., description="Polarimetric cross-channel difference VV_dB - VH_dB (float32)")
    valid_mask: Any = Field(..., description="Boolean mask (True = valid ocean, False = land/invalid)")
    vv_normalized: Any = Field(..., description="Min-max scaled [0, 1] VV band for ML ingestion (float32)")
    vh_normalized: Any = Field(..., description="Min-max scaled [0, 1] VH band for ML ingestion (float32)")
    ratio_normalized: Any = Field(..., description="Min-max scaled [0, 1] ratio band for ML ingestion (float32)")
    ground_truth: Optional[SyntheticGroundTruth] = Field(
        default=None,
        description="Deterministic ground truth annotations (for synthetic data)",
    )

    @property
    def shape(self) -> Tuple[int, int]:
        """Dimensions (height, width) of the raster scene."""
        return self.vv_db.shape  # type: ignore[no-any-return]

    @property
    def pixel_spacing(self) -> float:
        """Ground pixel spacing in meters."""
        return self.metadata.pixel_spacing

    @property
    def is_simulated(self) -> bool:
        """Flag indicating whether this scene is simulated or operational."""
        return self.metadata.is_simulated

    def get_channel_stack(self) -> np.ndarray:
        """Return a 3-channel (C, H, W) normalized float32 array ready for PyTorch ML ingestion.

        Channels:
            0: Normalized VV backscatter [0.0, 1.0]
            1: Normalized VH backscatter [0.0, 1.0]
            2: Normalized polarimetric ratio (VV_dB - VH_dB) [0.0, 1.0]
        """
        stack = np.stack(
            [self.vv_normalized, self.vh_normalized, self.ratio_normalized],
            axis=0,
        ).astype(np.float32)
        return stack


@runtime_checkable
class SARPreprocessorProtocol(Protocol):
    """Protocol defining the standard interface for SAR preprocessing engines."""

    def preprocess(
        self,
        raw_scene: Any,
        config: Optional[SARPreprocessorConfig] = None,
    ) -> PreprocessedSARResult:
        """Preprocess a raw SAR scene into calibrated, filtered, and normalized bands.

        Args:
            raw_scene: Raw SAR scene input container.
            config: Optional preprocessing configuration parameters.

        Returns:
            PreprocessedSARResult containing calibrated rasters, masks, and metadata.
        """
        ...


class Sentinel1SafeAdapterStub:
    """Interface-compliant adapter stub for operational Sentinel-1 Level-1 SAFE archives.

    NOTE: Sentinel-1 Level-1 GRD SAFE archives contain raw digital number (DN) GeoTIFF rasters
    accompanied by XML calibration annotation files (`calibration-s1a-*.xml`) that define
    range/azimuth dependent calibration vectors (sigmaNought, betaNought, gamma). Operational
    processing also requires Range Doppler Terrain Correction using digital elevation models (DEM)
    such as SRTM or Copernicus 30m.

    This stub defines the downstream interface contract. Invoking it in prototype mode raises
    ClientUnimplementedError with clear instructions.
    """

    def preprocess(
        self,
        raw_scene: Any,
        config: Optional[SARPreprocessorConfig] = None,
    ) -> PreprocessedSARResult:
        """Raise ClientUnimplementedError documenting future SAFE ingestion pipeline."""
        raise ClientUnimplementedError(
            "Sentinel-1 SAFE archive ingestion and radiometric LUT calibration is a future "
            "operational adapter. Use SyntheticSARPreprocessor for current synthetic pipelines.",
            details={"adapter": "Sentinel1SafeAdapterStub", "supported_mode": "prototype"},
        )

    def process(
        self,
        raw_scene: Any,
        config: Optional[SARPreprocessorConfig] = None,
    ) -> PreprocessedSARResult:
        """Convenience alias for preprocess."""
        return self.preprocess(raw_scene=raw_scene, config=config)
