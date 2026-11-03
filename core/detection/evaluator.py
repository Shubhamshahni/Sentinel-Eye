"""Automated Ground-Truth Evaluation Engine for SAR Detections.

Provides independent, objective benchmarking of algorithmic detection outputs against
synthetic ground truth for:
1. Marine Oil Spill Segmentation:
   - Mask Intersection over Union (IoU) on confirmed slicks and all slicks.
   - Pixel-level Precision, Recall, and F1-Score.
   - Surface area estimation relative error (%).
2. SAR Vessel Target Detection:
   - Bipartite greedy spatial matching with distance cutoff radius (meters).
   - Target-level True Positives (TP), False Positives (FP), False Negatives (FN).
   - Target Precision, Recall, and F1-Score.
   - Mean and Maximum Centroid Localization Error (meters).
   - Physical vessel length Mean Absolute Error (MAE in meters).

Scientific Integrity Guarantee:
- Evaluator operates purely as an external diagnostic scoring harness.
- Ground truth is NEVER accessed during inference and NEVER influences detection thresholds.
- All reports are explicitly flagged as synthetic benchmark evaluations
  (`is_simulated_benchmark = True`) with standardized academic disclaimers.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
import numpy as np
from PIL import Image, ImageDraw

from core.contracts.detection_contract import (
    DetectionEvaluationReport,
    OilSpillPolygon,
    SARSceneDetections,
    VesselDetection,
)
from core.contracts.types import GeoPoint
from core.sar.ard import AnalysisReadySARScene
from core.utils.geo import haversine_distance


class DetectionEvaluator:
    """Quantitative evaluation harness benchmarking SAR detections against ground truth."""

    def __init__(
        self,
        vessel_distance_cutoff_m: float = 50.0,
    ):
        """Initialize the DetectionEvaluator.

        Args:
            vessel_distance_cutoff_m: Maximum centroid distance in meters between a detection
                                      and ground truth target to qualify as a True Positive (default: 50.0 m).
        """
        self.vessel_distance_cutoff_m = float(vessel_distance_cutoff_m)

    @staticmethod
    def _rasterize_detected_spills(
        spills: Sequence[OilSpillPolygon],
        shape: Tuple[int, int],
        scene: AnalysisReadySARScene,
    ) -> np.ndarray:
        """Rasterize detected vector polygons into a 2D boolean mask."""
        mask_img = Image.new("1", (shape[1], shape[0]), 0)
        draw = ImageDraw.Draw(mask_img)

        for s in spills:
            coords = s.geometry.get("coordinates", [[]])[0]
            if len(coords) < 3:
                continue
            pixel_pts: List[Tuple[int, int]] = []
            for pt in coords:
                lon, lat = pt[0], pt[1]
                r, c = scene.geo_to_pixel(lat, lon, clamp=True)
                pixel_pts.append((int(c), int(r)))  # (x, y) = (col, row)
            if len(pixel_pts) >= 3:
                draw.polygon(pixel_pts, fill=1)

        return np.array(mask_img, dtype=bool)

    @staticmethod
    def _rasterize_gt_slicks(
        slicks: Sequence[Dict[str, Any]],
        shape: Tuple[int, int],
        scene: AnalysisReadySARScene,
    ) -> np.ndarray:
        """Rasterize ground-truth slick polygons into a 2D boolean mask."""
        mask_img = Image.new("1", (shape[1], shape[0]), 0)
        draw = ImageDraw.Draw(mask_img)

        for s in slicks:
            if "polygon_pixels" in s and len(s["polygon_pixels"]) >= 3:
                # polygon_pixels is [row, col] -> PIL requires (col, row) = (x, y)
                pts = [(int(c), int(r)) for r, c in s["polygon_pixels"]]
                draw.polygon(pts, fill=1)
            elif "polygon_geo" in s and len(s["polygon_geo"]) >= 3:
                pts = []
                for lat, lon in s["polygon_geo"]:
                    r, c = scene.geo_to_pixel(lat, lon, clamp=True)
                    pts.append((int(c), int(r)))
                draw.polygon(pts, fill=1)
            elif "pixel_bbox" in s:
                min_r, min_c, max_r, max_c = s["pixel_bbox"]
                draw.rectangle([min_c, min_r, max_c, max_r], fill=1)

        return np.array(mask_img, dtype=bool)

    def evaluate_spills(
        self,
        scene: AnalysisReadySARScene,
        detections: SARSceneDetections,
    ) -> Dict[str, float]:
        """Compute quantitative segmentation benchmark metrics for marine oil spills.

        Args:
            scene: Source scene containing synthetic ground-truth annotations.
            detections: Algorithmic SARSceneDetections container.

        Returns:
            Dictionary with slick evaluation metrics (IoU, precision, recall, area error).
        """
        if scene.ground_truth is None or not scene.ground_truth.oil_slicks:
            # Clean sea scenario with zero slicks
            det_spills = detections.oil_spills
            if not det_spills:
                return {
                    "iou_confirmed": 1.0,
                    "iou_all": 1.0,
                    "precision": 1.0,
                    "recall": 1.0,
                    "f1_score": 1.0,
                    "area_error_pct": 0.0,
                    "gt_confirmed_area_sq_km": 0.0,
                    "det_confirmed_area_sq_km": 0.0,
                    "total_detected_spills": 0.0,
                    "total_gt_slicks": 0.0,
                }
            else:
                return {
                    "iou_confirmed": 0.0,
                    "iou_all": 0.0,
                    "precision": 0.0,
                    "recall": 1.0,
                    "f1_score": 0.0,
                    "area_error_pct": 100.0,
                    "gt_confirmed_area_sq_km": 0.0,
                    "det_confirmed_area_sq_km": float(sum(s.area_sq_km for s in det_spills)),
                    "total_detected_spills": float(len(det_spills)),
                    "total_gt_slicks": 0.0,
                }

        gt_slicks = scene.ground_truth.oil_slicks
        h, w = scene.shape

        # Filter confirmed crude spills vs look-alikes
        gt_confirmed = [s for s in gt_slicks if not s.get("is_look_alike", False)]
        det_confirmed = [s for s in detections.oil_spills if not s.is_look_alike_suspect]

        # 1. Rasterize confirmed masks
        gt_mask_conf = self._rasterize_gt_slicks(gt_confirmed, (h, w), scene)
        det_mask_conf = self._rasterize_detected_spills(det_confirmed, (h, w), scene)

        # 2. Rasterize all masks (including look-alikes)
        gt_mask_all = self._rasterize_gt_slicks(gt_slicks, (h, w), scene)
        det_mask_all = self._rasterize_detected_spills(detections.oil_spills, (h, w), scene)

        # 3. Compute Confirmed IoU & Pixel-Level Metrics
        tp_px = int(np.sum(gt_mask_conf & det_mask_conf))
        fp_px = int(np.sum(det_mask_conf & (~gt_mask_conf)))
        fn_px = int(np.sum(gt_mask_conf & (~det_mask_conf)))
        union_px = tp_px + fp_px + fn_px

        iou_conf = float(tp_px / union_px) if union_px > 0 else (1.0 if np.sum(gt_mask_conf) == 0 else 0.0)

        # All Slicks IoU
        inter_all = int(np.sum(gt_mask_all & det_mask_all))
        union_all = int(np.sum(gt_mask_all | det_mask_all))
        iou_all = float(inter_all / union_all) if union_all > 0 else (1.0 if np.sum(gt_mask_all) == 0 else 0.0)

        precision = float(tp_px / (tp_px + fp_px)) if (tp_px + fp_px) > 0 else 1.0
        recall = float(tp_px / (tp_px + fn_px)) if (tp_px + fn_px) > 0 else 1.0
        f1 = float(2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        # 4. Surface area comparison
        gt_conf_area = float(sum(s.get("area_sq_km", 0.0) for s in gt_confirmed))
        det_conf_area = float(sum(s.area_sq_km for s in det_confirmed))
        area_error_pct = (
            float(abs(det_conf_area - gt_conf_area) / gt_conf_area * 100.0)
            if gt_conf_area > 0.0
            else 0.0
        )

        return {
            "iou_confirmed": round(iou_conf, 4),
            "iou_all": round(iou_all, 4),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "area_error_pct": round(area_error_pct, 2),
            "gt_confirmed_area_sq_km": round(gt_conf_area, 4),
            "det_confirmed_area_sq_km": round(det_conf_area, 4),
            "total_detected_spills": float(len(detections.oil_spills)),
            "total_gt_slicks": float(len(gt_slicks)),
        }

    def evaluate_vessels(
        self,
        scene: AnalysisReadySARScene,
        detections: SARSceneDetections,
    ) -> Dict[str, float]:
        """Compute quantitative detection and localization benchmark metrics for vessels.

        Uses greedy bipartite nearest-neighbor matching based on great-circle distance.

        Args:
            scene: Source scene containing synthetic ground-truth annotations.
            detections: Algorithmic SARSceneDetections container.

        Returns:
            Dictionary with vessel evaluation metrics (precision, recall, F1, localization error).
        """
        gt_vessels = (
            scene.ground_truth.vessel_targets
            if scene.ground_truth and scene.ground_truth.vessel_targets
            else []
        )
        det_vessels = detections.vessels

        if not gt_vessels and not det_vessels:
            return {
                "true_positives": 0.0,
                "false_positives": 0.0,
                "false_negatives": 0.0,
                "precision": 1.0,
                "recall": 1.0,
                "f1_score": 1.0,
                "mean_localization_error_m": 0.0,
                "max_localization_error_m": 0.0,
                "length_mae_m": 0.0,
                "total_detected_vessels": 0.0,
                "total_gt_vessels": 0.0,
            }

        if not gt_vessels and det_vessels:
            return {
                "true_positives": 0.0,
                "false_positives": float(len(det_vessels)),
                "false_negatives": 0.0,
                "precision": 0.0,
                "recall": 1.0,
                "f1_score": 0.0,
                "mean_localization_error_m": 0.0,
                "max_localization_error_m": 0.0,
                "length_mae_m": 0.0,
                "total_detected_vessels": float(len(det_vessels)),
                "total_gt_vessels": 0.0,
            }

        # Build candidate pairs with distance in meters
        candidate_pairs: List[Tuple[float, int, int]] = []
        for d_idx, d in enumerate(det_vessels):
            d_loc = d.location
            for g_idx, g in enumerate(gt_vessels):
                g_loc = GeoPoint(lat=g["center_lat"], lon=g["center_lon"])
                dist_m = haversine_distance(d_loc, g_loc, unit="m")
                candidate_pairs.append((dist_m, d_idx, g_idx))

        # Sort candidate matches by increasing distance
        candidate_pairs.sort(key=lambda x: x[0])

        matched_d_indices = set()
        matched_g_indices = set()
        matched_records: List[Tuple[float, int, int]] = []

        for dist_m, d_idx, g_idx in candidate_pairs:
            if dist_m <= self.vessel_distance_cutoff_m:
                if d_idx not in matched_d_indices and g_idx not in matched_g_indices:
                    matched_d_indices.add(d_idx)
                    matched_g_indices.add(g_idx)
                    matched_records.append((dist_m, d_idx, g_idx))

        tp = len(matched_records)
        fp = len(det_vessels) - tp
        fn = len(gt_vessels) - tp

        precision = float(tp / (tp + fp)) if (tp + fp) > 0 else 1.0
        recall = float(tp / (tp + fn)) if (tp + fn) > 0 else 1.0
        f1 = float(2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        loc_errors = [m[0] for m in matched_records]
        mean_loc_err = float(np.mean(loc_errors)) if loc_errors else 0.0
        max_loc_err = float(np.max(loc_errors)) if loc_errors else 0.0

        # Physical length Mean Absolute Error (MAE) on matched targets
        length_diffs = []
        for _, d_idx, g_idx in matched_records:
            d_len = det_vessels[d_idx].estimated_length_m
            g_len = gt_vessels[g_idx].get("length_m")
            if d_len is not None and g_len is not None:
                length_diffs.append(abs(d_len - g_len))
        length_mae = float(np.mean(length_diffs)) if length_diffs else 0.0

        return {
            "true_positives": float(tp),
            "false_positives": float(fp),
            "false_negatives": float(fn),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "mean_localization_error_m": round(mean_loc_err, 2),
            "max_localization_error_m": round(max_loc_err, 2),
            "length_mae_m": round(length_mae, 2),
            "total_detected_vessels": float(len(det_vessels)),
            "total_gt_vessels": float(len(gt_vessels)),
        }

    def evaluate(
        self,
        scene: AnalysisReadySARScene,
        detections: SARSceneDetections,
    ) -> DetectionEvaluationReport:
        """Run comprehensive multi-modal benchmark evaluation and generate formal report.

        Args:
            scene: Source scene containing synthetic ground-truth annotations.
            detections: Algorithmic SARSceneDetections container to evaluate.

        Returns:
            Validated DetectionEvaluationReport instance.
        """
        slick_metrics = self.evaluate_spills(scene, detections)
        vessel_metrics = self.evaluate_vessels(scene, detections)

        # Formulate executive summary verdict
        iou_c = slick_metrics.get("iou_confirmed", 0.0)
        v_f1 = vessel_metrics.get("f1_score", 0.0)
        mean_loc = vessel_metrics.get("mean_localization_error_m", 0.0)
        tp = int(vessel_metrics.get("true_positives", 0))
        fp = int(vessel_metrics.get("false_positives", 0))
        fn = int(vessel_metrics.get("false_negatives", 0))

        summary = (
            f"Benchmark Evaluation for scene [{scene.scene_id}]: "
            f"Oil Slick IoU (confirmed) = {iou_c:.3f} (area error: {slick_metrics.get('area_error_pct', 0.0):.1f}%); "
            f"Vessel Detection F1 = {v_f1:.3f} (TP={tp}, FP={fp}, FN={fn}, "
            f"mean localization error = {mean_loc:.2f} m). "
            f"Verdict: {'EXCELLENT' if (iou_c >= 0.70 and v_f1 >= 0.85) else 'ACCEPTABLE'}."
        )

        return DetectionEvaluationReport(
            scene_id=scene.scene_id,
            evaluation_timestamp=datetime.now(timezone.utc),
            slick_metrics=slick_metrics,
            vessel_metrics=vessel_metrics,
            evaluation_summary=summary,
            is_simulated_benchmark=True,
            benchmark_disclaimer=(
                "SYNTHETIC BENCHMARK EVALUATION: Metrics evaluated against synthetic ground truth. "
                "Does not represent real-world Sentinel-1 operational accuracy."
            ),
        )
