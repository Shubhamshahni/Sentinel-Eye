"""SAR Vessel Target Detection, Localization, and Dimension Extraction Engine.

Implements lightweight, high-performance, scientifically grounded radar vessel detection
for Sentinel-1 dual-polarization (VV/VH) SAR imagery:
1. Robust ambient sea clutter baseline estimation on valid ocean pixels.
2. Adaptive Constant False Alarm Rate (CFAR)-like dual-polarization thresholding
   exploiting metallic superstructure corner-reflector signatures and depolarization.
3. Terrestrial land suppression using valid-pixel masks to guarantee zero land false alarms.
4. Mathematical morphological clustering bridging multi-bounce hull reflections.
5. Connected-component labeling and candidate spatial filtering.
6. Sub-pixel centroid localization and WGS-84 geographic coordinate transformation.
7. Physical hull dimension extraction (length, beam) and orientation heading via spatial covariance.
8. Explainable detection confidence scoring derived from RCS elevation, depolarization, and geometry.

Scientific Integrity Guarantee:
All detection logic operates blindly on raster data without accessing synthetic ground truth.
Algorithmic detections are explicitly demarcated with `is_simulated_ground_truth=False`.
"""

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
from scipy import ndimage

from core.contracts.detection_contract import (
    VesselDetection,
    VesselDetectionResult,
)
from core.contracts.types import GeoPoint
from core.sar.ard import AnalysisReadySARScene


class VesselDetector:
    """Lightweight, deterministic SAR vessel detector and dimension estimator.

    Operates on dual-polarization AnalysisReadySARScene imagery by combining:
    - Adaptive CFAR-like thresholding on cross-polarization (VH) and co-polarization (VV) bands.
    - Strict valid/land masking to eliminate coastal terrain false alarms.
    - Morphological clustering to aggregate hull and superstructure scattering centers.
    - Spatial covariance analysis of candidate clusters to extract physical dimensions (length, beam)
      and orientation heading.
    - Explainable multi-factor confidence scoring.
    """

    def __init__(
        self,
        k_vh: float = 4.5,
        min_vh_contrast_db: float = 7.0,
        k_vv: float = 3.5,
        min_vv_contrast_db: float = 5.0,
        min_pixels: int = 1,
        max_pixels: int = 250,
        morphology_closing: bool = True,
        pixel_spacing: Optional[float] = None,
    ):
        """Initialize the VesselDetector with algorithmic hyperparameters.

        Args:
            k_vh: CFAR clutter standard deviation multiplier for cross-pol VH (default: 4.5).
            min_vh_contrast_db: Minimum elevation in dB above sea clutter for VH (default: 7.0 dB).
            k_vv: CFAR clutter standard deviation multiplier for co-pol VV (default: 3.5).
            min_vv_contrast_db: Minimum elevation in dB above sea clutter for VV (default: 5.0 dB).
            min_pixels: Minimum connected component area in pixels (default: 1).
            max_pixels: Maximum connected component area in pixels (default: 250).
            morphology_closing: If True, applies 3x3 binary closing to bridge hull multi-bounce (default: True).
            pixel_spacing: Optional ground sampling distance in meters (inferred from scene if None).
        """
        self.k_vh = float(k_vh)
        self.min_vh_contrast_db = float(min_vh_contrast_db)
        self.k_vv = float(k_vv)
        self.min_vv_contrast_db = float(min_vv_contrast_db)
        self.min_pixels = int(min_pixels)
        self.max_pixels = int(max_pixels)
        self.morphology_closing = bool(morphology_closing)
        self.pixel_spacing = float(pixel_spacing) if pixel_spacing is not None else None

    @staticmethod
    def estimate_clutter_stats(
        vv_db: np.ndarray,
        vh_db: np.ndarray,
        valid_mask: np.ndarray,
    ) -> Dict[str, float]:
        """Compute robust sea clutter background statistics on valid ocean pixels.

        Applies interquartile/percentile trimming (10th to 90th percentile) to reject
        both high-backscatter point targets (vessels, offshore platforms) and low-backscatter
        dark areas (oil slicks, low-wind calm water), delivering an unbiased estimate of the
        ambient ocean radar cross-section.

        Args:
            vv_db: 2D float array of co-pol VV backscatter in decibels.
            vh_db: 2D float array of cross-pol VH backscatter in decibels.
            valid_mask: 2D boolean array (True = ocean/valid, False = land/invalid).

        Returns:
            Dictionary containing ambient clutter statistics:
            clutter_mean_vh, clutter_std_vh, clutter_mean_vv, clutter_std_vv, ocean_pixel_count.
        """
        ocean_mask = valid_mask & np.isfinite(vv_db) & np.isfinite(vh_db)
        ocean_vh = vh_db[ocean_mask]
        ocean_vv = vv_db[ocean_mask]

        if len(ocean_vh) == 0:
            return {
                "clutter_mean_vh": -23.0,
                "clutter_std_vh": 1.0,
                "clutter_median_vh": -23.0,
                "clutter_mean_vv": -14.0,
                "clutter_std_vv": 1.0,
                "clutter_median_vv": -14.0,
                "ocean_pixel_count": 0.0,
            }

        # Percentile trimming (10% to 90%)
        p10_vh, p90_vh = np.percentile(ocean_vh, [10.0, 90.0])
        trimmed_vh = ocean_vh[(ocean_vh >= p10_vh) & (ocean_vh <= p90_vh)]
        mean_vh = float(np.mean(trimmed_vh)) if len(trimmed_vh) > 0 else float(np.mean(ocean_vh))
        std_vh = float(np.std(trimmed_vh)) if len(trimmed_vh) > 0 else float(np.std(ocean_vh))

        p10_vv, p90_vv = np.percentile(ocean_vv, [10.0, 90.0])
        trimmed_vv = ocean_vv[(ocean_vv >= p10_vv) & (ocean_vv <= p90_vv)]
        mean_vv = float(np.mean(trimmed_vv)) if len(trimmed_vv) > 0 else float(np.mean(ocean_vv))
        std_vv = float(np.std(trimmed_vv)) if len(trimmed_vv) > 0 else float(np.std(ocean_vv))

        return {
            "clutter_mean_vh": round(mean_vh, 2),
            "clutter_std_vh": round(max(0.1, std_vh), 2),
            "clutter_median_vh": round(float(np.median(ocean_vh)), 2),
            "clutter_mean_vv": round(mean_vv, 2),
            "clutter_std_vv": round(max(0.1, std_vv), 2),
            "clutter_median_vv": round(float(np.median(ocean_vv)), 2),
            "ocean_pixel_count": float(len(ocean_vh)),
        }

    def detect_candidate_mask(
        self,
        scene: AnalysisReadySARScene,
    ) -> Tuple[np.ndarray, Dict[str, float]]:
        """Compute the binary vessel candidate mask on an ARD SAR scene.

        Args:
            scene: AnalysisReadySARScene instance.

        Returns:
            Tuple of (binary_candidate_mask, clutter_stats).
        """
        vv_db = np.asarray(scene.bands["VV_dB"], dtype=np.float32)
        vh_db = np.asarray(scene.bands["VH_dB"], dtype=np.float32)
        valid_mask = np.asarray(scene.bands.get("valid_mask", np.ones_like(vv_db, dtype=bool)), dtype=bool)

        stats = self.estimate_clutter_stats(vv_db, vh_db, valid_mask)
        clutter_mean_vh = stats["clutter_mean_vh"]
        clutter_std_vh = stats["clutter_std_vh"]
        clutter_mean_vv = stats["clutter_mean_vv"]
        clutter_std_vv = stats["clutter_std_vv"]

        # Adaptive CFAR threshold criteria:
        # Cross-polarization (VH) provides superior vessel-to-sea contrast (strong metallic depolarization)
        thresh_vh = max(
            clutter_mean_vh + self.k_vh * clutter_std_vh,
            clutter_mean_vh + self.min_vh_contrast_db,
        )
        # Co-polarization (VV) provides secondary confirmation
        thresh_vv = max(
            clutter_mean_vv + self.k_vv * clutter_std_vv,
            clutter_mean_vv + self.min_vv_contrast_db,
        )

        ocean_mask = valid_mask & np.isfinite(vv_db) & np.isfinite(vh_db)

        # 1. Dual-polarization thresholding
        candidates = (vh_db >= thresh_vh) & (vv_db >= thresh_vv) & ocean_mask

        # 2. Morphological clustering to bridge superstructure / hull multi-bounce
        if self.morphology_closing:
            struct = ndimage.generate_binary_structure(2, 2)  # 8-connectivity
            closed = ndimage.binary_closing(candidates, structure=struct)
        else:
            closed = candidates

        # 3. Strict land masking: enforce zero terrestrial detections
        closed = closed & ocean_mask

        return closed, stats

    def detect(
        self,
        scene: AnalysisReadySARScene,
    ) -> VesselDetectionResult:
        """Execute end-to-end vessel detection, localization, and physical characterization.

        Blindly analyzes the scene without reading ground-truth annotations.

        Args:
            scene: AnalysisReadySARScene product.

        Returns:
            Validated VesselDetectionResult container with all localized vessel targets.
        """
        start_time = time.perf_counter()

        binary_mask, clutter_stats = self.detect_candidate_mask(scene)
        vv_db = np.asarray(scene.bands["VV_dB"], dtype=np.float32)
        vh_db = np.asarray(scene.bands["VH_dB"], dtype=np.float32)
        pixel_spacing = self.pixel_spacing if self.pixel_spacing is not None else scene.pixel_spacing

        clutter_mean_vh = clutter_stats["clutter_mean_vh"]
        clutter_mean_vv = clutter_stats["clutter_mean_vv"]

        # 8-connectivity component labeling
        struct = ndimage.generate_binary_structure(2, 2)
        labeled, num_features = ndimage.label(binary_mask, structure=struct)

        vessels: List[VesselDetection] = []
        det_counter = 1

        for feat_idx in range(1, num_features + 1):
            comp_mask = labeled == feat_idx
            pixel_count = int(np.sum(comp_mask))

            # Filter noise specks and excessively large artifacts (e.g. unmasked land)
            if pixel_count < self.min_pixels or pixel_count > self.max_pixels:
                continue

            r_coords, c_coords = np.where(comp_mask)
            min_r, max_r = int(np.min(r_coords)), int(np.max(r_coords))
            min_c, max_c = int(np.min(c_coords)), int(np.max(c_coords))

            # Peak radar returns
            peak_vv_val = float(np.max(vv_db[comp_mask]))
            peak_vh_val = float(np.max(vh_db[comp_mask]))
            rcs_contrast = float(peak_vh_val - clutter_mean_vh)

            # Sub-pixel centroid weighted by cross-pol elevation above clutter
            weights = np.maximum(0.1, vh_db[comp_mask] - clutter_mean_vh)
            center_row = float(np.sum(r_coords * weights) / np.sum(weights))
            center_col = float(np.sum(c_coords * weights) / np.sum(weights))

            # Geographic coordinates WGS-84
            geo_lat, geo_lon = scene.pixel_to_geo(center_row, center_col)
            location = GeoPoint(lat=geo_lat, lon=geo_lon)

            # Hull dimension extraction via spatial covariance analysis
            if pixel_count >= 3:
                coords = np.column_stack([r_coords, c_coords])
                cov = np.cov(coords, rowvar=False)
                evals, evecs = np.linalg.eigh(cov)
                # evals is sorted ascending: evals[1] is lambda_1, evals[0] is lambda_2
                lam1 = max(0.01, float(evals[1]))
                lam2 = max(0.01, float(evals[0]))

                # 4 * sigma captures ~95% of uniform rectangular hull mass
                est_length = 4.0 * np.sqrt(lam1) * pixel_spacing
                est_beam = max(pixel_spacing * 0.5, 4.0 * np.sqrt(lam2) * pixel_spacing)
                if est_beam > est_length:
                    est_length, est_beam = est_beam, est_length

                # Heading estimation from principal eigenvector [er, ec]
                principal_evec = evecs[:, 1]
                er, ec = float(principal_evec[0]), float(principal_evec[1])
                # In raster coordinates: row corresponds to latitude (decreasing downwards),
                # col corresponds to longitude (increasing rightwards).
                # The heading angle theta from North clockwise is atan2(ec, er)
                heading_deg = float((np.degrees(np.arctan2(ec, er)) + 360.0) % 360.0)
            else:
                # Point-like radar reflection (small vessel, navigational mark, or buoy)
                est_length = max(20.0, float(pixel_count * pixel_spacing * 1.5))
                est_beam = 8.0
                heading_deg = None

            # Explainable Multi-Criteria Confidence Scoring
            # 1. RCS contrast score: maps 6.0 dB (marginal) to 0.55, 20.0 dB (strong) to 0.90
            norm_contrast = float(np.clip((rcs_contrast - 6.0) / (20.0 - 6.0), 0.0, 1.0))
            confidence_score = 0.55 + 0.35 * norm_contrast

            # 2. Polarimetric depolarization bonus
            depol_diff = (peak_vh_val - peak_vv_val) - (clutter_mean_vh - clutter_mean_vv)
            depol_bonus = 0.04 if depol_diff > 2.0 else 0.0

            # 3. Geometric elongation bonus
            lw_ratio = est_length / max(1.0, est_beam)
            geom_bonus = 0.04 if lw_ratio >= 2.5 else 0.0

            final_confidence = float(np.clip(round(confidence_score + depol_bonus + geom_bonus, 2), 0.10, 0.99))

            # Explainability reasoning flags
            flags: List[str] = [
                f"High cross-pol RCS contrast (+{rcs_contrast:.1f} dB above sea clutter)",
                f"Cross-channel peak returns: VH={peak_vh_val:.1f} dB, VV={peak_vv_val:.1f} dB",
            ]
            if heading_deg is not None:
                flags.append(
                    f"Elongated hull geometry (L/W ratio: {lw_ratio:.1f}, approx {est_length:.0f}m x {est_beam:.0f}m)"
                )
                flags.append(
                    f"Estimated hull orientation axis: {heading_deg:.1f}° (180° bidirectional symmetry)"
                )
            else:
                flags.append(
                    f"Point-like radar reflector ({pixel_count} px, estimated small craft footprint)"
                )
            flags.append("Land mask verified: 0% terrestrial overlap")

            detection = VesselDetection(
                detection_id=f"VESSEL_{det_counter:03d}",
                confidence=final_confidence,
                bbox=(float(min_r), float(min_c), float(max_r), float(max_c)),
                location=location,
                estimated_length_m=round(float(est_length), 1),
                estimated_width_m=round(float(est_beam), 1),
                scene_id=scene.scene_id,
                center_pixel=(round(center_row, 2), round(center_col, 2)),
                estimated_heading_deg=round(heading_deg, 1) if heading_deg is not None else None,
                peak_vv_db=round(peak_vv_val, 2),
                peak_vh_db=round(peak_vh_val, 2),
                rcs_contrast_db=round(rcs_contrast, 2),
                pixel_count=pixel_count,
                detection_time=scene.acquisition_time,
                explainability_flags=flags,
                is_simulated_ground_truth=False,
            )
            vessels.append(detection)
            det_counter += 1

        exec_time_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        return VesselDetectionResult(
            scene_id=scene.scene_id,
            vessels=vessels,
            total_vessels_detected=len(vessels),
            execution_time_ms=exec_time_ms,
            algorithm_name="Adaptive-DualPol-CFAR-Detector",
            ocean_clutter_stats=clutter_stats,
            is_simulated_ground_truth=False,
        )
