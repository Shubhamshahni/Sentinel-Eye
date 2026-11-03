"""SAR Radiometric Calibration & Decibel Scaling Module.

Implements numerically stable conversions between linear radar backscatter (sigma0)
and logarithmic decibel scale (sigma0_dB), and applies Sentinel-1 sensor-specific
Noise Equivalent Sigma Zero (NESZ) noise floor thresholds.
"""

from typing import Union
import numpy as np

from core.contracts.types import PolarizationEnum


# Sentinel-1 IW mode typical Noise Equivalent Sigma Zero (NESZ) floors in dB
S1_NESZ_FLOOR_VV_DB = -24.0
S1_NESZ_FLOOR_VH_DB = -29.0


def linear_to_decibel(
    linear_raster: np.ndarray,
    epsilon: float = 1e-7,
) -> np.ndarray:
    """Convert linear radar backscatter (sigma0) to decibels (sigma0_dB).

    Uses a numerically stable vectorized logarithmic transformation:
        sigma0_dB = 10.0 * log10(max(sigma0, 0.0) + epsilon)

    Args:
        linear_raster: NumPy array of linear backscatter intensity (sigma0).
        epsilon: Small positive regularizer to prevent log10(0) and -inf (default: 1e-7).

    Returns:
        NumPy float32 array in decibel (dB) scale.
    """
    safe_linear = np.maximum(linear_raster, 0.0, dtype=np.float32)
    db_raster = 10.0 * np.log10(safe_linear + np.float32(epsilon))
    return db_raster.astype(np.float32)


def decibel_to_linear(
    db_raster: np.ndarray,
) -> np.ndarray:
    """Convert decibel radar backscatter (sigma0_dB) to linear intensity (sigma0).

    Uses the exact analytical inverse transformation:
        sigma0 = 10.0 ** (sigma0_dB / 10.0)

    Args:
        db_raster: NumPy array of backscatter in decibels.

    Returns:
        NumPy float32 array of linear radar backscatter (sigma0).
    """
    db_arr = np.asarray(db_raster, dtype=np.float32)
    linear_raster = np.power(10.0, db_arr / 10.0, dtype=np.float32)
    return linear_raster.astype(np.float32)


def apply_noise_floor_clipping(
    db_raster: np.ndarray,
    polarization: Union[str, PolarizationEnum],
) -> np.ndarray:
    """Clip radar backscatter at the Sentinel-1 Noise Equivalent Sigma Zero (NESZ) floor.

    In Sentinel-1 C-band SAR (IW mode), backscatter measurements below the NESZ
    are dominated by thermal receiver noise rather than surface scatter.
    Standard nominal noise floors:
        - VV: -24.0 dB
        - VH: -29.0 dB (cross-polarization has lower thermal floor)

    Args:
        db_raster: NumPy array of backscatter in decibels.
        polarization: Polarization channel ('VV', 'VH', or PolarizationEnum).

    Returns:
        NumPy float32 array clipped at the polarization noise floor.
    """
    pol_str = polarization.value if isinstance(polarization, PolarizationEnum) else str(polarization).upper()

    if pol_str == "VV":
        floor = S1_NESZ_FLOOR_VV_DB
    elif pol_str == "VH":
        floor = S1_NESZ_FLOOR_VH_DB
    else:
        # Default fallback for unlisted or custom channels
        floor = S1_NESZ_FLOOR_VH_DB

    clipped = np.maximum(db_raster, np.float32(floor))
    return clipped.astype(np.float32)
