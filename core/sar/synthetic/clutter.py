"""Radar sea clutter generation with multi-look speckle statistics.

Simulates realistic C-band radar sea surface backscatter for Sentinel-1 GRD observations.
"""

from typing import Dict, Optional, Tuple
import numpy as np


# Nominal mean radar backscatter (linear sigma0) by sea state
# Calibrated to physical C-band ocean measurements:
# - VV: Dominated by Bragg scattering (-14 dB calm, -10 dB moderate, -7 dB rough)
# - VH: Cross-polarization with minimal ocean depolarization (~9 dB below VV)
SEA_STATE_PROFILES: Dict[str, Dict[str, float]] = {
    "calm": {
        "mean_vv_db": -14.0,
        "mean_vh_db": -23.0,
        "mean_vv": 10.0 ** (-14.0 / 10.0),  # ~0.0398
        "mean_vh": 10.0 ** (-23.0 / 10.0),  # ~0.0050
    },
    "moderate": {
        "mean_vv_db": -10.0,
        "mean_vh_db": -19.0,
        "mean_vv": 10.0 ** (-10.0 / 10.0),  # ~0.1000
        "mean_vh": 10.0 ** (-19.0 / 10.0),  # ~0.0126
    },
    "rough": {
        "mean_vv_db": -7.0,
        "mean_vh_db": -16.0,
        "mean_vv": 10.0 ** (-7.0 / 10.0),   # ~0.1995
        "mean_vh": 10.0 ** (-16.0 / 10.0),   # ~0.0251
    },
}


def get_sea_state_means(sea_state: str = "moderate") -> Tuple[float, float]:
    """Retrieve mean linear backscatter (sigma0) for VV and VH polarizations."""
    profile = SEA_STATE_PROFILES.get(sea_state.lower(), SEA_STATE_PROFILES["moderate"])
    return profile["mean_vv"], profile["mean_vh"]


def generate_sea_clutter(
    shape: Tuple[int, int] = (512, 512),
    sea_state: str = "moderate",
    looks: float = 4.4,
    seed: Optional[int] = 42,
) -> Tuple[np.ndarray, np.ndarray]:
    """Generate realistic synthetic SAR sea clutter for dual-polarization (VV/VH) channels.

    Models multi-look SAR intensity using a Gamma distribution:
        p(I) ~ Gamma(shape=L, scale=mu/L)
    where L is the equivalent number of looks (L ~ 4.4 for Sentinel-1 IW GRDH)
    and mu is the mean linear backscatter cross-section.

    Args:
        shape: Dimensions of raster (height, width).
        sea_state: Ocean surface state ('calm', 'moderate', 'rough').
        looks: Equivalent number of independent radar looks.
        seed: Deterministic random seed.

    Returns:
        Tuple of (vv_clutter, vh_clutter) as 2D float32 NumPy arrays.
    """
    rng = np.random.default_rng(seed)

    mean_vv, mean_vh = get_sea_state_means(sea_state)

    # Sample multiplicative speckle from Gamma distribution
    vv_clutter = rng.gamma(shape=looks, scale=mean_vv / looks, size=shape).astype(np.float32)
    vh_clutter = rng.gamma(shape=looks, scale=mean_vh / looks, size=shape).astype(np.float32)

    return vv_clutter, vh_clutter
