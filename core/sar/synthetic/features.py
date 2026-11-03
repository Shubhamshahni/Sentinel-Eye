"""Feature injectors for simulated SAR observations.

Simulates radar signatures for:
1. Oil slicks (capillary wave damping, Marangoni effect, look-alikes)
2. Vessel targets (corner reflectors, depolarizing cross-pol returns, oriented hull footprints)
3. Coastal land boundaries (diffuse terrain roughness)
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from core.contracts.sar_contract import OilSlickFeatureConfig, VesselFeatureConfig


def inject_oil_slicks(
    vv_raster: np.ndarray,
    vh_raster: np.ndarray,
    slicks: List[OilSlickFeatureConfig],
    pixel_spacing: float = 10.0,
    rng: Optional[np.random.Generator] = None,
) -> Tuple[np.ndarray, np.ndarray, List[Dict[str, Any]]]:
    """Inject simulated oil slicks and look-alikes into SAR intensity rasters.

    Physical mechanism:
    Thin oil films dampen capillary and short gravity ocean waves, causing specular
    reflection away from the radar antenna. This produces distinct 'dark spots' in
    both VV and VH channels with 6 dB to 14 dB backscatter reduction.

    Args:
        vv_raster: 2D float32 array of VV linear intensity.
        vh_raster: 2D float32 array of VH linear intensity.
        slicks: List of slick feature configurations.
        pixel_spacing: Ground sampling resolution in meters.
        rng: Optional random generator for minor boundary perturbations.

    Returns:
        Tuple of (updated_vv, updated_vh, ground_truth_slicks).
    """
    if rng is None:
        rng = np.random.default_rng(42)

    h, w = vv_raster.shape
    y_grid, x_grid = np.mgrid[0:h, 0:w]
    ground_truth: List[Dict[str, Any]] = []

    for idx, slick in enumerate(slicks):
        cr, cc = slick.row, slick.col
        major_a = max(3, slick.major_axis_px)
        minor_b = max(2, slick.minor_axis_px)
        theta = np.radians(slick.rotation_deg)

        # Coordinate transformation into rotated ellipse frame
        dy = y_grid - cr
        dx = x_grid - cc
        rot_y = dy * np.cos(theta) + dx * np.sin(theta)
        rot_x = -dy * np.sin(theta) + dx * np.cos(theta)

        # Elliptical distance metric
        dist_sq = (rot_y / major_a) ** 2 + (rot_x / minor_b) ** 2

        # Damping factor: dB attenuation to linear multiplier
        # e.g., 10 dB damping -> factor = 10^(-1.0) = 0.10
        attenuation = float(10.0 ** (-slick.damping_ratio_db / 10.0))

        # Core mask and transition zone
        core_mask = dist_sq <= 1.0
        transition_mask = (dist_sq > 1.0) & (dist_sq <= 1.44)  # 1.0 to 1.2 in distance

        # Apply core damping
        vv_raster[core_mask] *= attenuation
        vh_raster[core_mask] *= attenuation

        # Apply smooth gradient falloff in transition zone
        if np.any(transition_mask):
            # Normalized progress from boundary (1.0) to outer edge (1.2)
            dist = np.sqrt(dist_sq[transition_mask])
            falloff = (dist - 1.0) / 0.2  # 0 at boundary to 1 at outer edge
            trans_factor = attenuation + (1.0 - attenuation) * falloff
            vv_raster[transition_mask] *= trans_factor.astype(np.float32)
            vh_raster[transition_mask] *= trans_factor.astype(np.float32)

        # Calculate metrics for ground truth
        pixel_count = int(np.sum(core_mask))
        area_sq_km = float(pixel_count * (pixel_spacing * pixel_spacing) / 1e6)

        # Pixel bounding box
        rows_in_slick = y_grid[core_mask]
        cols_in_slick = x_grid[core_mask]
        if len(rows_in_slick) > 0:
            min_r = int(np.min(rows_in_slick))
            max_r = int(np.max(rows_in_slick))
            min_c = int(np.min(cols_in_slick))
            max_c = int(np.max(cols_in_slick))
        else:
            min_r, max_r = cr, cr
            min_c, max_c = cc, cc

        # Calculate boundary polygon vertices (32 vertices around the ellipse)
        t_vals = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        ell_y = major_a * np.cos(t_vals)
        ell_x = minor_b * np.sin(t_vals)
        poly_rows = np.clip(np.round(cr + ell_y * np.cos(theta) - ell_x * np.sin(theta)), 0, h - 1).astype(int)
        poly_cols = np.clip(np.round(cc + ell_y * np.sin(theta) + ell_x * np.cos(theta)), 0, w - 1).astype(int)
        polygon_pixels = [[int(r), int(c)] for r, c in zip(poly_rows, poly_cols)]

        ground_truth.append({
            "slick_id": f"SLICK_{idx + 1:03d}",
            "center_pixel": [cr, cc],
            "pixel_bbox": [min_r, min_c, max_r, max_c],
            "polygon_pixels": polygon_pixels,
            "major_axis_px": major_a,
            "minor_axis_px": minor_b,
            "rotation_deg": slick.rotation_deg,
            "damping_ratio_db": slick.damping_ratio_db,
            "area_sq_km": round(area_sq_km, 4),
            "is_look_alike": slick.is_look_alike,
        })

    return vv_raster, vh_raster, ground_truth


def inject_vessel_targets(
    vv_raster: np.ndarray,
    vh_raster: np.ndarray,
    vessels: List[VesselFeatureConfig],
    pixel_spacing: float = 10.0,
    rng: Optional[np.random.Generator] = None,
) -> Tuple[np.ndarray, np.ndarray, List[Dict[str, Any]]]:
    """Inject simulated vessel targets with realistic corner-reflector signatures.

    Physical mechanism:
    Metallic superstructures and hull-sea right angles create dihedral/trihedral
    corner reflectors producing strong returns (+15 dB to +25 dB above sea clutter).
    Ships strongly depolarize radar waves, creating very high contrast in the
    cross-polarized (VH) channel.

    Args:
        vv_raster: 2D float32 array of VV linear intensity.
        vh_raster: 2D float32 array of VH linear intensity.
        vessels: List of vessel feature configurations.
        pixel_spacing: Ground sampling resolution in meters.
        rng: Optional random generator.

    Returns:
        Tuple of (updated_vv, updated_vh, ground_truth_vessels).
    """
    if rng is None:
        rng = np.random.default_rng(42)

    h, w = vv_raster.shape
    y_grid, x_grid = np.mgrid[0:h, 0:w]
    ground_truth: List[Dict[str, Any]] = []

    # Estimate local background clutter levels
    mean_vv = float(np.mean(vv_raster)) if vv_raster.size > 0 else 0.1
    mean_vh = float(np.mean(vh_raster)) if vh_raster.size > 0 else 0.012

    for idx, ship in enumerate(vessels):
        cr, cc = ship.row, ship.col

        # Approximate hull dimensions in pixels
        length_px = max(2, int(round(ship.length_m / pixel_spacing)))
        beam_px = max(1, int(round(ship.beam_m / pixel_spacing)))
        theta = np.radians(ship.heading_deg)

        # Coordinate transformation into vessel-oriented frame
        dy = y_grid - cr
        dx = x_grid - cc
        # Along-hull (length) and across-hull (beam) coordinates
        along_hull = dy * np.cos(theta) + dx * np.sin(theta)
        across_hull = -dy * np.sin(theta) + dx * np.cos(theta)

        # Hull mask (elongated footprint)
        semi_len = max(1.0, length_px / 2.0)
        semi_beam = max(0.5, beam_px / 2.0)
        hull_mask = ((along_hull / semi_len) ** 2 + (across_hull / semi_beam) ** 2) <= 1.0

        if not np.any(hull_mask):
            # Fallback for small vessels: single-pixel hotspot
            if 0 <= cr < h and 0 <= cc < w:
                hull_mask[cr, cc] = True

        # Target peak intensity based on RCS multiplier
        # VV return
        vv_peak = mean_vv * ship.rcs_multiplier
        # VH return: Ships strongly depolarize radar waves; cross-pol return is elevated
        vh_peak = mean_vh * (ship.rcs_multiplier * 1.6)

        # Center hotspot (superstructure mast / bridge reflection)
        center_r_idx = np.clip(cr, 0, h - 1)
        center_c_idx = np.clip(cc, 0, w - 1)

        vv_raster[hull_mask] = np.maximum(vv_raster[hull_mask], vv_peak * 0.75)
        vh_raster[hull_mask] = np.maximum(vh_raster[hull_mask], vh_peak * 0.75)

        # Superstructure point peak
        vv_raster[center_r_idx, center_c_idx] = max(vv_raster[center_r_idx, center_c_idx], vv_peak)
        vh_raster[center_r_idx, center_c_idx] = max(vh_raster[center_r_idx, center_c_idx], vh_peak)

        # Bounding box
        box_half = max(semi_len, semi_beam) + 2
        min_r = max(0, int(cr - box_half))
        max_r = min(h - 1, int(cr + box_half))
        min_c = max(0, int(cc - box_half))
        max_c = min(w - 1, int(cc + box_half))

        ground_truth.append({
            "target_id": f"VESSEL_{idx + 1:03d}",
            "center_pixel": [cr, cc],
            "pixel_bbox": [min_r, min_c, max_r, max_c],
            "length_m": ship.length_m,
            "beam_m": ship.beam_m,
            "heading_deg": ship.heading_deg,
            "rcs_multiplier": ship.rcs_multiplier,
        })

    return vv_raster, vh_raster, ground_truth


def inject_coastal_land(
    vv_raster: np.ndarray,
    vh_raster: np.ndarray,
    shape: Tuple[int, int],
    rng: Optional[np.random.Generator] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Inject a simulated coastal land boundary with high radar backscatter.

    Args:
        vv_raster: 2D float32 array of VV intensity.
        vh_raster: 2D float32 array of VH intensity.
        shape: Raster dimensions (height, width).
        rng: Optional random generator.

    Returns:
        Tuple of (updated_vv, updated_vh, land_mask).
    """
    if rng is None:
        rng = np.random.default_rng(42)

    h, w = shape
    land_mask = np.zeros((h, w), dtype=bool)

    # Simple realistic coastline: top 15% of rows with a sinusoidal shoreline
    y_indices, x_indices = np.mgrid[0:h, 0:w]
    shoreline_row = int(h * 0.15) + (np.sin(x_indices / 30.0) * (h * 0.04)).astype(int)
    land_mask = y_indices < shoreline_row

    # Land radar backscatter: strong, rough diffuse scattering (~ -4 dB)
    land_mean_vv = 0.398  # ~ -4 dB
    land_mean_vh = 0.158  # ~ -8 dB

    land_vv = rng.gamma(shape=3.0, scale=land_mean_vv / 3.0, size=(h, w)).astype(np.float32)
    land_vh = rng.gamma(shape=3.0, scale=land_mean_vh / 3.0, size=(h, w)).astype(np.float32)

    vv_raster[land_mask] = land_vv[land_mask]
    vh_raster[land_mask] = land_vh[land_mask]

    return vv_raster, vh_raster, land_mask


def create_slick_mask(slick_info: Dict[str, Any], shape: Tuple[int, int]) -> np.ndarray:
    """Generate a 2D boolean mask for an oil slick annotation in raster pixel coordinates.

    Args:
        slick_info: Dictionary containing 'center_pixel', 'major_axis_px',
                    'minor_axis_px', and 'rotation_deg'.
        shape: Raster dimensions (height, width).

    Returns:
        2D boolean NumPy array where True indicates the slick core region.
    """
    h, w = shape
    cr, cc = slick_info["center_pixel"]
    major_a = max(1, slick_info["major_axis_px"])
    minor_b = max(1, slick_info["minor_axis_px"])
    theta = np.radians(slick_info.get("rotation_deg", 0.0))

    y_grid, x_grid = np.mgrid[0:h, 0:w]
    dy = y_grid - cr
    dx = x_grid - cc
    rot_y = dy * np.cos(theta) + dx * np.sin(theta)
    rot_x = -dy * np.sin(theta) + dx * np.cos(theta)
    return (((rot_y / major_a) ** 2 + (rot_x / minor_b) ** 2) <= 1.0).astype(bool)
