"""Adaptive Speckle Noise Reduction Filters for SAR Imagery.

Implements the standard Lee speckle filter (J.S. Lee, 1980) using fast, vectorized
SciPy ndimage uniform filters. The Lee filter operates on linear intensity data under
a multiplicative noise model:
    z = x * v
where:
    z is the observed speckled pixel intensity,
    x is the noise-free radar cross section,
    v is multiplicative speckle noise with E[v] = 1 and Var(v) = 1 / L,
    L is the Equivalent Number of Looks (ENL).
"""

import numpy as np
from scipy.ndimage import uniform_filter


def lee_filter(
    intensity_raster: np.ndarray,
    window_size: int = 5,
    looks: float = 4.4,
) -> np.ndarray:
    """Apply the standard adaptive Lee speckle filter to a linear SAR intensity raster.

    The Lee filter adapts smoothing weights based on local scene statistics:
        - In homogeneous open water (Var(z) ~ (mean^2) / L): Weight W -> 0, outputting
          the local mean to suppress clutter speckle variance by > 40-80%.
        - At point targets and vessels (Var(z) >> (mean^2) / L): Weight W -> 1, preserving
          sharp vessel peaks (>= 95% of peak intensity).
        - At slick edges and boundaries: preserves high-contrast transitions.

    Args:
        intensity_raster: 2D NumPy array of linear radar backscatter intensity (sigma0 >= 0).
        window_size: Odd integer kernel size (default: 5 for 5x5 window).
        looks: Equivalent Number of Looks (ENL), default 4.4 for Sentinel-1 IW GRDH.

    Returns:
        Filtered 2D NumPy float32 array with reduced speckle noise.

    Raises:
        ValueError: If window_size is even, < 3, or looks <= 0.
    """
    if window_size < 3 or window_size % 2 == 0:
        raise ValueError(f"window_size must be an odd integer >= 3, got {window_size}")
    if looks <= 0.0:
        raise ValueError(f"looks must be strictly positive, got {looks}")

    arr = np.asarray(intensity_raster, dtype=np.float32)
    if arr.ndim != 2:
        raise ValueError(f"intensity_raster must be 2-dimensional (H, W), got shape {arr.shape}")

    # Handle NaNs if present (e.g., pre-masked land or invalid borders)
    nan_mask = np.isnan(arr)
    has_nans = np.any(nan_mask)
    if has_nans:
        # Fill NaNs with 0 temporarily for uniform filter calculation
        z = np.where(nan_mask, 0.0, arr).astype(np.float32)
    else:
        z = np.maximum(arr, 0.0).astype(np.float32)

    # Local statistics via fast uniform filtering (mode='reflect' prevents edge attenuation)
    mean_z = uniform_filter(z, size=window_size, mode="reflect")
    mean_z2 = uniform_filter(z * z, size=window_size, mode="reflect")
    var_z = np.maximum(mean_z2 - (mean_z * mean_z), 0.0)

    # Multiplicative noise variance sigma_v^2 = 1 / L
    sigma_v2 = np.float32(1.0 / looks)

    # Adaptive weighting factor: W = max(0.0, 1.0 - (sigma_v^2 * mean^2) / Var(z))
    denom = np.maximum(var_z, np.float32(1e-10))
    noise_component = (sigma_v2 * (mean_z * mean_z)) / denom
    weight = np.clip(1.0 - noise_component, 0.0, 1.0).astype(np.float32)

    # Filtered estimate: x_hat = mean_z + W * (z - mean_z)
    x_hat = mean_z + weight * (z - mean_z)
    filtered = np.maximum(x_hat, 0.0).astype(np.float32)

    if has_nans:
        filtered[nan_mask] = np.nan

    return filtered
