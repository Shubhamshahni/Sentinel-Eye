"""Unified SAR Detection Orchestration Pipeline.

Ties together marine oil spill segmentation (Plan 03-01) and SAR vessel detection (Plan 03-02)
into an integrated, end-to-end detection engine:
1. Executes OilSpillSegmenter on AnalysisReadySARScene raster bands.
2. Executes VesselDetector on AnalysisReadySARScene raster bands.
3. Performs cross-validation and spatial proximity correlation between detected vessels
   and oil slicks (identifying potential suspect polluters for Phase 4 AIS correlation).
4. Assembles the composite SARSceneDetections contract preserving metadata, geographic extent,
   and synthetic provenance.
5. Provides multi-format serialization (JSON manifest, GeoJSON feature collections, visual overlays).

Scientific Integrity Guarantee:
The detection pipeline operates blindly on radar imagery without accessing ground-truth labels.
All algorithmic outputs are explicitly flagged with `is_simulated_ground_truth = False`.
"""

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from core.contracts.detection_contract import (
    OilSpillDetectionResult,
    OilSpillPolygon,
    SARSceneDetections,
    VesselDetection,
    VesselDetectionResult,
)
from core.contracts.types import GeoPoint
from core.detection.oil_spill import OilSpillSegmenter
from core.detection.vessel import VesselDetector
from core.sar.ard import AnalysisReadySARScene
from core.utils.geo import haversine_distance


class SARDetectorPipeline:
    """End-to-end SAR detection orchestrator for vessel targets and marine oil spills.

    Executes detection algorithms blindly against AnalysisReadySARScene products,
    correlates spatial proximity between vessels and slicks, and serializes clean
    manifests for downstream Phase 4 AIS correlation.
    """

    def __init__(
        self,
        spill_segmenter: Optional[OilSpillSegmenter] = None,
        vessel_detector: Optional[VesselDetector] = None,
        proximity_threshold_km: float = 5.0,
    ):
        """Initialize the SAR detection pipeline.

        Args:
            spill_segmenter: Configured OilSpillSegmenter instance (default created if None).
            vessel_detector: Configured VesselDetector instance (default created if None).
            proximity_threshold_km: Distance in km below which a vessel is flagged as suspect
                                    adjacent to an oil slick (default: 5.0 km).
        """
        self.spill_segmenter = spill_segmenter or OilSpillSegmenter()
        self.vessel_detector = vessel_detector or VesselDetector()
        self.proximity_threshold_km = float(proximity_threshold_km)

    def detect(
        self,
        scene: AnalysisReadySARScene,
    ) -> SARSceneDetections:
        """Execute unified detection across both vessel and oil spill modalities.

        Blindly analyzes radar backscatter bands without accessing ground-truth annotations.

        Args:
            scene: AnalysisReadySARScene product.

        Returns:
            Validated SARSceneDetections composite container.
        """
        start_time = time.perf_counter()

        # 1. Execute Oil Spill Segmentation
        spill_result: OilSpillDetectionResult = self.spill_segmenter.detect(scene)

        # 2. Execute Vessel Target Detection
        vessel_result: VesselDetectionResult = self.vessel_detector.detect(scene)

        # 3. Cross-modal proximity correlation (Suspect Polluter Analysis)
        vessels = list(vessel_result.vessels)
        spills = list(spill_result.spills)
        correlations: List[Dict[str, Any]] = []

        for v_idx, vessel in enumerate(vessels):
            v_loc = vessel.location
            for spill in spills:
                s_loc = spill.centroid_geo
                if s_loc is None and "coordinates" in spill.geometry:
                    coords = spill.geometry["coordinates"][0]
                    if coords:
                        mean_lon = sum(pt[0] for pt in coords) / len(coords)
                        mean_lat = sum(pt[1] for pt in coords) / len(coords)
                        s_loc = GeoPoint(lat=mean_lat, lon=mean_lon)

                if s_loc is not None:
                    dist_km = haversine_distance(v_loc, s_loc, unit="km")
                    dist_nm = haversine_distance(v_loc, s_loc, unit="nm")
                    is_adj = dist_km <= self.proximity_threshold_km

                    corr_entry = {
                        "vessel_id": vessel.detection_id,
                        "vessel_location": {"lat": v_loc.lat, "lon": v_loc.lon},
                        "spill_id": spill.spill_id,
                        "spill_location": {"lat": s_loc.lat, "lon": s_loc.lon},
                        "distance_km": round(dist_km, 3),
                        "distance_nm": round(dist_nm, 3),
                        "is_adjacent": is_adj,
                        "spill_severity": spill.severity,
                        "is_look_alike": spill.is_look_alike_suspect,
                    }
                    correlations.append(corr_entry)

                    if is_adj:
                        # Append proximity hint to vessel explainability flags
                        prox_flag = f"Adjacent to spill {spill.spill_id} ({dist_km:.2f} km / {dist_nm:.2f} nm)"
                        if prox_flag not in vessel.explainability_flags:
                            vessel.explainability_flags.append(prox_flag)

        # Sort correlations by ascending distance
        correlations.sort(key=lambda x: x["distance_km"])

        total_elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        # 4. Construct unified composite contract
        return SARSceneDetections(
            scene_id=scene.scene_id,
            detection_time=scene.acquisition_time,
            vessels=vessels,
            oil_spills=spills,
            total_vessels=len(vessels),
            total_spills=len(spills),
            total_spill_area_sq_km=round(spill_result.total_spill_area_sq_km, 4),
            execution_time_ms=total_elapsed_ms,
            bbox=scene.bbox,
            is_simulated_ground_truth=False,  # Explicit algorithmic output guarantee
            algorithm_metadata={
                "pipeline_version": "1.0.0",
                "spill_algorithm": spill_result.algorithm_name,
                "vessel_algorithm": vessel_result.algorithm_name,
                "spill_execution_time_ms": spill_result.execution_time_ms,
                "vessel_execution_time_ms": vessel_result.execution_time_ms,
                "spill_ocean_clutter": spill_result.ocean_clutter_stats,
                "vessel_ocean_clutter": vessel_result.ocean_clutter_stats,
                "proximity_threshold_km": self.proximity_threshold_km,
            },
            vessel_spill_correlations=correlations,
        )

    def process_and_save(
        self,
        scene: AnalysisReadySARScene,
        output_dir: Union[str, Path],
        save_overlay: bool = True,
    ) -> Tuple[SARSceneDetections, Optional[Path]]:
        """Execute detection, persist structured outputs, and optionally render visual overlay.

        Args:
            scene: AnalysisReadySARScene product.
            output_dir: Folder to store detection manifests and overlays.
            save_overlay: If True, renders and saves detection overlay PNG.

        Returns:
            Tuple of (SARSceneDetections, overlay_path_or_None).
        """
        out_p = Path(output_dir)
        out_p.mkdir(parents=True, exist_ok=True)

        detections = self.detect(scene)
        detections.save_detections(out_p)

        overlay_path: Optional[Path] = None
        if save_overlay:
            from core.detection.visualizer import DetectionOverlayGenerator

            overlay_file = out_p / "detection_overlay.png"
            overlay_path = DetectionOverlayGenerator.save_overlay_png(
                scene=scene,
                detections=detections,
                output_path=overlay_file,
            )

        return detections, overlay_path


# Convenient class alias
SARFeatureDetector = SARDetectorPipeline
