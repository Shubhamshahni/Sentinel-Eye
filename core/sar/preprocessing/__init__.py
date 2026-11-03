"""Sentinel-1 SAR Preprocessing & Noise Reduction Engine.

Provides adaptive speckle filtering (Lee filter), decibel scaling, NESZ noise floor
handling, land masking, polarimetric channel feature extraction, and preprocessing pipelines.
"""

from core.sar.preprocessing.base import (
    PreprocessedSARResult,
    SARPreprocessorConfig,
    SARPreprocessorProtocol,
    Sentinel1SafeAdapterStub,
    SpeckleFilterType,
)
from core.sar.preprocessing.calibration import (
    S1_NESZ_FLOOR_VH_DB,
    S1_NESZ_FLOOR_VV_DB,
    apply_noise_floor_clipping,
    decibel_to_linear,
    linear_to_decibel,
)
from core.sar.preprocessing.masking import (
    apply_land_mask,
    compute_polarimetric_difference,
    create_valid_mask,
    normalize_to_range,
)
from core.sar.preprocessing.pipeline import SyntheticSARPreprocessor
from core.sar.preprocessing.speckle import lee_filter

__all__ = [
    # Base Protocol & Config
    "SARPreprocessorConfig",
    "SARPreprocessorProtocol",
    "Sentinel1SafeAdapterStub",
    "PreprocessedSARResult",
    "SpeckleFilterType",
    # Radiometric Calibration & Scaling
    "linear_to_decibel",
    "decibel_to_linear",
    "apply_noise_floor_clipping",
    "S1_NESZ_FLOOR_VV_DB",
    "S1_NESZ_FLOOR_VH_DB",
    # Speckle Filtering
    "lee_filter",
    # Masking & Features
    "apply_land_mask",
    "create_valid_mask",
    "compute_polarimetric_difference",
    "normalize_to_range",
    # Pipeline Orchestration
    "SyntheticSARPreprocessor",
]
