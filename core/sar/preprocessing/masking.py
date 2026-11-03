"""Land Masking, Polarimetric Feature Extraction & Normalization Module.

Provides functions for masking terrestrial and invalid data regions, computing
polarimetric cross-channel backscatter differences (VV_dB - VH_dB), and dynamic range
normalization for downstream machine learning ingestion.
"""

from typing import Optional, Tuple
import numpy as np


def apply_land_mask(
    raster: np.ndarray,
    land_mask: Optional[np.ndarray],
    fill_value: float = np.nan,
) -> np.ndarray:
    """Mask out terrestrial land pixels to suppress terrestrial false positives.

    Args:
        raster: 2D NumPy array of radar backscatter or derived features.
        land_mask: Optional 2D boolean array where True indicates land pixels.
        fill_value: Replacement value for land pixels (default: np.nan).

    Returns:
        NumPy float32 array with land pixels replaced by fill_value.
    """
    arr = np.asarray(raster, dtype=np.float32).copy()
    if land_mask is None:
        return arr

    mask = np.asarray(land_mask, dtype=bool)
    if mask.shape != arr.shape:
        raise ValueError(f"land_mask shape {mask.shape} does not match raster shape {arr.shape}")

    arr[mask] = np.float32(fill_value)
    return arr


def create_valid_mask(
    shape: Tuple[int, int],
    land_mask: Optional[np.ndarray] = None,
    invalid_mask: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Create a unified boolean mask indicating valid marine ocean pixels.

    Args:
        shape: Dimensions (height, width) of the target scene.
        land_mask: Optional boolean array (True = land).
        invalid_mask: Optional boolean array (True = missing/invalid/corrupted).

    Returns:
        Boolean 2D array where True = valid marine ocean data, False = land or invalid.
    """
    valid = np.ones(shape, dtype=bool)

    if land_mask is not None:
        valid = valid & (~np.asarray(land_mask, dtype=bool))

    if invalid_mask is not None:
        valid = valid & (~np.asarray(invalid_mask, dtype=bool))

    return valid


def compute_polarimetric_difference(
    vv_db: np.ndarray,
    vh_db: np.ndarray,
) -> np.ndarray:
    """Compute the cross-polarization decibel difference: (sigma0_VV_dB - sigma0_VH_dB).

    This polarimetric feature represents the co-to-cross polarization ratio
    (10 * log10(sigma0_VV / sigma0_VH)) in decibels. It is effective for discriminating
    oil slicks (strong mineral capillary damping across polarizations) from biogenic
    look-alikes and low-wind areas.

    Args:
        vv_db: 2D NumPy array of VV backscatter in decibels.
        vh_db: 2D NumPy array of VH backscatter in decibels.

    Returns:
        2D NumPy float32 array representing (VV_dB - VH_dB).
    """
    vv_arr = np.asarray(vv_db, dtype=np.float32)
    vh_arr = np.asarray(vh_db, dtype=np.float32)

    if vv_arr.shape != vh_arr.shape:
        raise ValueError(f"Shape mismatch: vv_db {vv_arr.shape} vs vh_db {vh_arr.shape}")

    ratio_db = vv_arr - vh_arr
    return ratio_db.astype(np.float32)


def normalize_to_range(
    raster: np.ndarray,
    min_val: Optional[float] = None,
    max_val: Optional[float] = None,
    clip_percentiles: Optional[Tuple[float, float]] = (1.0, 99.0),
    valid_mask: Optional[np.ndarray] = None,
    fill_invalid: float = 0.0,
) -> np.ndarray:
    """Normalize a backscatter raster to [0.0, 1.0] for machine learning model ingestion.

    Supports either explicit min/max calibration bounds or data-driven percentile clipping.
    Invalid or masked pixels (NaN, Inf, or valid_mask == False) are filled with fill_invalid
    to produce clean tensors for PyTorch / TensorFlow without NaN contamination.

    Args:
        raster: 2D NumPy array to normalize.
        min_val: Optional explicit lower bound mapping to 0.0.
        max_val: Optional explicit upper bound mapping to 1.0.
        clip_percentiles: Tuple of (lower_pct, upper_pct) used if bounds are None (default: (1.0, 99.0)).
        valid_mask: Optional boolean mask where True indicates valid pixels to include.
        fill_invalid: Value assigned to invalid or masked pixels (default: 0.0).

    Returns:
        2D NumPy float32 array with valid values strictly bounded in [0.0, 1.0].
    """
    arr = np.asarray(raster, dtype=np.float32)

    # Determine valid data subset
    is_finite = np.isfinite(arr)
    if valid_mask is not None:
        effective_valid = is_finite & np.asarray(valid_mask, dtype=bool)
    else:
        effective_valid = is_finite

    # Determine normalization scaling bounds
    if min_val is None or max_val is None:
        valid_values = arr[effective_valid]
        if valid_values.size == 0:
            # All invalid or empty scene
            return np.full_like(arr, fill_invalid, dtype=np.float32)

        p_low, p_high = clip_percentiles if clip_percentiles is not None else (1.0, 99.0)
        calc_min = float(np.percentile(valid_values, p_low)) if min_val is None else min_val
        calc_max = float(np.percentile(valid_values, p_high)) if max_val is None else max_val
    else:
        calc_min = float(min_val)
        calc_max = float(max_val)

    # Prevent division by zero if raster is constant
    range_span = calc_max - calc_min
    if range_span <= 1e-7:
        out = np.zeros_like(arr, dtype=np.float32)
        out[effective_valid] = 0.5
        out[~effective_valid] = fill_invalid
        return out

    # Clip and scale
    clipped = np.clip(arr, calc_min, calc_max)
    normalized = (clipped - calc_min) / range_span
    normalized = np.clip(normalized, 0.0, 1.0).astype(np.float32)

    # Replace invalid / masked pixels with fill_invalid
    normalized[~effective_valid] = np.float32(fill_invalid)

    return normalized
