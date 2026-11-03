"""Unified Ocean Drift Simulation Engine orchestrator.

Coordinates:
1. Ingestion of SAR scene detections (oil spill segmentation & vessel targets).
2. Environmental current grid acquisition and graceful offline synthetic fallback.
3. Multi-component surface drift forcing (current, wind-leeway, Stokes drift).
4. Forward Lagrangian particle advection forecast.
5. Deterministic reverse-time backward advection and expanding source-origin uncertainty cone.
6. AIS historical track spatio-temporal intersection and joint uncertainty scoring.
7. Independent Phase 4 suspicion and Phase 5 drift compatibility preservation.
8. RFC 7946 GeoJSON and structured JSON export pipeline for downstream Phase 6/7 integration.
"""

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from core.ais.parser import LocalAISParser
from core.cmems.reader import LocalCMEMSReader
from core.contracts.ais_contract import AISTrack
from core.contracts.cmems_contract import OceanCurrentGrid
from core.contracts.correlation_contract import AISCorrelationResult
from core.contracts.detection_contract import OilSpillPolygon, SARSceneDetections
from core.contracts.drift_contract import (
    BackwardSimulationResult,
    DriftSimulationConfig,
    IntegrationMethodEnum,
    OceanDriftResult,
    StokesDriftVector,
    VesselDriftCompatibility,
    WindVector,
)
from core.contracts.types import BoundingBox, GeoPoint
from core.drift.advection import LagrangianAdvectionEngine
from core.drift.backward import BackwardTrajectorySimulator
from core.drift.compatibility import DriftTrackCompatibilityAnalyzer
from core.drift.environment import EnvironmentalFieldProvider


class OceanDriftEngine:
    """Unified coordinator for hydrodynamic ocean drift simulation and source attribution."""

    def __init__(
        self,
        reader: Optional[LocalCMEMSReader] = None,
        compatibility_analyzer: Optional[DriftTrackCompatibilityAnalyzer] = None,
    ) -> None:
        """Initialize Ocean Drift Engine.

        Args:
            reader: Optional LocalCMEMSReader for grid ingestion or synthetic generation.
            compatibility_analyzer: Optional DriftTrackCompatibilityAnalyzer instance.
        """
        self.reader = reader or LocalCMEMSReader()
        self.compatibility_analyzer = compatibility_analyzer or DriftTrackCompatibilityAnalyzer()

    def simulate_scene_drift(
        self,
        detections: Union[SARSceneDetections, Path, str, Dict[str, Any]],
        correlation: Optional[Union[AISCorrelationResult, Path, str, Dict[str, Any]]] = None,
        ais_tracks: Optional[Union[Dict[int, AISTrack], Sequence[AISTrack], Path, str]] = None,
        current_source: Optional[Union[OceanCurrentGrid, Path, str]] = None,
        wind: Optional[WindVector] = None,
        stokes: Optional[StokesDriftVector] = None,
        config: Optional[DriftSimulationConfig] = None,
        lookback_hours: float = 12.0,
        forecast_hours: float = 24.0,
    ) -> OceanDriftResult:
        """Run complete forward drift forecast, backward source reconstruction, and candidate compatibility scoring.

        Args:
            detections: SAR scene detections containing oil spill polygons.
            correlation: Optional Phase 4 AIS correlation result containing candidate vessels and suspicion scores.
            ais_tracks: Optional AIS tracks (dict, sequence, or file path) for historical trajectory comparison.
            current_source: Optional OceanCurrentGrid or path to CMEMS NetCDF file.
            wind: Optional WindVector for leeway forcing.
            stokes: Optional StokesDriftVector for wave drift.
            config: Optional DriftSimulationConfig overriding defaults.
            lookback_hours: Duration of reverse-time origin reconstruction in hours (default 12.0).
            forecast_hours: Duration of forward slick dispersion forecast in hours (default 24.0).

        Returns:
            OceanDriftResult containing forward/backward trajectories, compatibility scores, and rankings.
        """
        t_start = time.perf_counter()

        # 1. Parse SAR scene detections
        scene_dets = self._parse_detections(detections)
        scene_id = scene_dets.scene_id
        det_time = scene_dets.detection_time
        if det_time.tzinfo is None:
            det_time = det_time.replace(tzinfo=timezone.utc)
        else:
            det_time = det_time.astimezone(timezone.utc)

        # 2. Extract primary oil spill polygon
        primary_spill = self._extract_primary_spill(scene_dets)
        spill_id = primary_spill.spill_id
        centroid = primary_spill.centroid_geo or GeoPoint(lat=0.0, lon=0.0)

        # 3. Acquire environmental current grid
        current_grid, fallback_used, data_source = self._acquire_current_grid(
            current_source=current_source,
            centroid=centroid,
            det_time=det_time,
            bbox=scene_dets.bbox,
        )

        # 4. Construct EnvironmentalFieldProvider
        env = EnvironmentalFieldProvider(
            grid=current_grid,
            wind=wind,
            stokes=stokes,
        )

        # 5. Forward Lagrangian Particle Advection Forecast
        fwd_cfg = (
            config.model_copy(update={"duration_hours": forecast_hours, "enable_diffusion": True})
            if config is not None
            else DriftSimulationConfig(
                start_time=det_time,
                duration_hours=forecast_hours,
                timestep_seconds=120,
                integration_method=IntegrationMethodEnum.RK2,
                enable_diffusion=True,
                particle_count=50,
            )
        )
        fwd_engine = LagrangianAdvectionEngine(env=env, config=fwd_cfg)
        init_radius_m = (
            float(primary_spill.major_axis_m)
            if primary_spill.major_axis_m and primary_spill.major_axis_m > 0.0
            else max(200.0, math.sqrt(primary_spill.area_sq_km * 1e6 / math.pi))
        )
        fwd_trajectory = fwd_engine.simulate_forward(
            origin=centroid,
            initial_uncertainty_radius_m=init_radius_m,
        )
        fwd_trajectory = fwd_trajectory.model_copy(update={"spill_id": spill_id, "direction": "FORWARD"})

        # 6. Backward Reverse-Time Source Origin Reconstruction
        bwd_cfg = (
            config.model_copy(update={"duration_hours": lookback_hours, "enable_diffusion": False})
            if config is not None
            else DriftSimulationConfig(
                start_time=det_time,
                duration_hours=lookback_hours,
                timestep_seconds=120,
                integration_method=IntegrationMethodEnum.RK2,
                enable_diffusion=False,
                particle_count=50,
            )
        )
        bwd_sim = BackwardTrajectorySimulator(env=env, config=bwd_cfg, reader=self.reader)
        bwd_result = bwd_sim.simulate_backward(
            spill=primary_spill,
            detection_time=det_time,
            lookback_hours=lookback_hours,
            initial_radius_m=init_radius_m,
        )

        # 7. Ingest AIS correlation and tracks
        corr_result = self._parse_correlation(correlation)
        track_map = self._parse_tracks(ais_tracks)

        # 8. Evaluate candidate vessel compatibility
        compatibilities = self._evaluate_candidates(
            correlation=corr_result,
            track_map=track_map,
            backward_result=bwd_result,
        )

        # 9. Deterministic Candidate Rankings
        # Rank by drift compatibility score descending, then CPA distance ascending, then vessel_id ascending
        ranked_drift = sorted(
            compatibilities,
            key=lambda c: (
                -c.drift_compatibility_score,
                c.cpa_distance_km if c.cpa_distance_km is not None else float("inf"),
                c.vessel_id,
            ),
        )

        # Rank by combined investigative score descending
        ranked_combined = sorted(
            compatibilities,
            key=lambda c: (
                -(c.combined_investigative_score if c.combined_investigative_score is not None else c.drift_compatibility_score),
                c.cpa_distance_km if c.cpa_distance_km is not None else float("inf"),
                c.vessel_id,
            ),
        )

        elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 1)

        sim_id = f"sim_{scene_id}_{spill_id}_{int(det_time.timestamp())}"

        return OceanDriftResult(
            simulation_id=sim_id,
            scene_id=scene_id,
            spill_id=spill_id,
            simulation_time=datetime.now(timezone.utc),
            forward_trajectory=fwd_trajectory,
            backward_simulation=bwd_result,
            vessel_compatibilities=compatibilities,
            ranked_by_drift_compatibility=ranked_drift,
            ranked_by_combined_priority=ranked_combined,
            execution_time_ms=elapsed_ms,
            fallback_synthetic_used=fallback_used or bwd_result.fallback_synthetic_used,
            data_source=data_source,
            is_synthetic=True,
            provenance="SYNTHETIC_SIMULATION",
        )

    def export_results(
        self,
        result: OceanDriftResult,
        output_dir: Union[Path, str],
    ) -> Dict[str, Path]:
        """Export simulation artifacts to JSON and RFC 7946 GeoJSON files."""
        return result.save_exports(output_dir)

    def _parse_detections(self, detections: Union[SARSceneDetections, Path, str, Dict[str, Any]]) -> SARSceneDetections:
        """Parse detections input into SARSceneDetections."""
        if isinstance(detections, SARSceneDetections):
            return detections
        elif isinstance(detections, (str, Path)):
            p = Path(detections)
            return SARSceneDetections.model_validate_json(p.read_text(encoding="utf-8"))
        elif isinstance(detections, dict):
            return SARSceneDetections.model_validate(detections)
        raise ValueError(f"Unsupported detections input type: {type(detections)}")

    def _extract_primary_spill(self, scene_dets: SARSceneDetections) -> OilSpillPolygon:
        """Select primary oil spill polygon (largest surface area)."""
        if not scene_dets.oil_spills:
            # Create synthetic default spill at scene center if scene has no detections
            center_lat = (scene_dets.bbox.min_lat + scene_dets.bbox.max_lat) / 2.0 if scene_dets.bbox else 1.25
            center_lon = (scene_dets.bbox.min_lon + scene_dets.bbox.max_lon) / 2.0 if scene_dets.bbox else 103.85
            return OilSpillPolygon(
                spill_id=f"SPILL_DEF_{scene_dets.scene_id}",
                confidence=0.85,
                geometry={"type": "Point", "coordinates": [center_lon, center_lat]},
                centroid_geo=GeoPoint(lat=center_lat, lon=center_lon),
                area_sq_km=2.0,
                severity="MODERATE",
                detection_time=scene_dets.detection_time,
            )

        # Select spill with highest surface area
        return max(scene_dets.oil_spills, key=lambda s: s.area_sq_km)

    def _acquire_current_grid(
        self,
        current_source: Optional[Union[OceanCurrentGrid, Path, str]],
        centroid: GeoPoint,
        det_time: datetime,
        bbox: Optional[BoundingBox],
    ) -> Tuple[OceanCurrentGrid, bool, str]:
        """Load or synthetically generate ocean current grid with spatial coverage."""
        if isinstance(current_source, OceanCurrentGrid):
            if current_source.is_in_bounds(centroid.lat, centroid.lon):
                return (current_source, False, current_source.dataset_id)
            # Spatial mismatch: fallback to synthetic
            fallback_grid = self._generate_fallback_grid(centroid, det_time, bbox)
            return (fallback_grid, True, "SYNTHETIC_OFFLINE_FALLBACK")

        elif isinstance(current_source, (str, Path)):
            p = Path(current_source)
            if p.exists():
                try:
                    grid = self.reader.read_grid(p)
                    if grid.is_in_bounds(centroid.lat, centroid.lon):
                        return (grid, False, grid.dataset_id)
                except Exception:
                    pass

        # Fallback to synthetic grid
        fallback_grid = self._generate_fallback_grid(centroid, det_time, bbox)
        return (fallback_grid, True, "SYNTHETIC_OFFLINE_FALLBACK")

    def _generate_fallback_grid(
        self,
        centroid: GeoPoint,
        det_time: datetime,
        bbox: Optional[BoundingBox],
    ) -> OceanCurrentGrid:
        """Generate a realistic synthetic current grid enclosing the centroid."""
        if bbox is not None and bbox.contains(centroid):
            grid_bbox = bbox
        else:
            span = 1.0
            grid_bbox = BoundingBox(
                min_lat=round(centroid.lat - span, 4),
                min_lon=round(centroid.lon - span, 4),
                max_lat=round(centroid.lat + span, 4),
                max_lon=round(centroid.lon + span, 4),
            )

        return self.reader.generate_synthetic_grid(
            bbox=grid_bbox,
            resolution_deg=0.08,
            timestamp=det_time,
            mean_u=0.25,
            mean_v=-0.12,
        )

    def _parse_correlation(
        self,
        correlation: Optional[Union[AISCorrelationResult, Path, str, Dict[str, Any]]],
    ) -> Optional[AISCorrelationResult]:
        """Parse correlation input into AISCorrelationResult."""
        if correlation is None:
            return None
        if isinstance(correlation, AISCorrelationResult):
            return correlation
        elif isinstance(correlation, (str, Path)):
            p = Path(correlation)
            if p.exists():
                return AISCorrelationResult.model_validate_json(p.read_text(encoding="utf-8"))
            return None
        elif isinstance(correlation, dict):
            return AISCorrelationResult.model_validate(correlation)
        return None

    def _parse_tracks(
        self,
        ais_tracks: Optional[Union[Dict[int, AISTrack], Sequence[AISTrack], Path, str]],
    ) -> Dict[int, AISTrack]:
        """Extract mapping of MMSI to AISTrack from various inputs."""
        if ais_tracks is None:
            return {}
        if isinstance(ais_tracks, dict):
            return {int(k): v for k, v in ais_tracks.items() if isinstance(v, AISTrack)}
        elif isinstance(ais_tracks, (list, tuple)):
            return {t.mmsi: t for t in ais_tracks if isinstance(t, AISTrack)}
        elif isinstance(ais_tracks, (str, Path)):
            p = Path(ais_tracks)
            if p.exists():
                parser = LocalAISParser()
                records = parser.parse_file(p)
                return parser.parse_tracks(records)
        return {}

    def _evaluate_candidates(
        self,
        correlation: Optional[AISCorrelationResult],
        track_map: Dict[int, AISTrack],
        backward_result: BackwardSimulationResult,
    ) -> List[VesselDriftCompatibility]:
        """Evaluate each candidate vessel against the backward origin cone."""
        compatibilities: List[VesselDriftCompatibility] = []

        if correlation is not None:
            # Use correlated vessels
            candidates = correlation.priority_ranked_vessels or correlation.correlated_vessels
            for cand in candidates:
                vessel_id = cand.vessel_id
                mmsi = cand.mmsi
                name = cand.vessel_name
                v_type = cand.vessel_type
                inst_dist = cand.distance_to_spill_km
                inst_score = cand.priority.total_score if cand.priority else None

                track = track_map.get(mmsi) if mmsi is not None else None

                comp = self.compatibility_analyzer.evaluate_vessel_track(
                    vessel_id=vessel_id,
                    track=track,
                    backward_result=backward_result,
                    instantaneous_proximity_km=inst_dist,
                    instantaneous_score=inst_score,
                    vessel_name=name,
                    vessel_type=v_type,
                    mmsi=mmsi,
                )
                compatibilities.append(comp)

        elif track_map:
            # Fallback to direct tracks if correlation result was not provided
            for mmsi, track in track_map.items():
                vessel_id = f"VESSEL_MMSI_{mmsi}"
                comp = self.compatibility_analyzer.evaluate_vessel_track(
                    vessel_id=vessel_id,
                    track=track,
                    backward_result=backward_result,
                    vessel_name=track.vessel_name,
                    mmsi=mmsi,
                )
                compatibilities.append(comp)

        return compatibilities
