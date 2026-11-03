"""Unified Phase 4 AIS Correlation and Polluter Candidate Prioritization Engine.

Coordinates the end-to-end Track B workflow:
1. Ingests and parses SAR detections and AIS tracks.
2. Evaluates temporal mismatch defenses to prevent false attribution across disjoint time horizons.
3. Interpolates active AIS tracks to the exact SAR scene acquisition timestamp with dynamic uncertainty.
4. Executes optimal 1-to-1 Kuhn-Munkres bipartite spatial-kinematic correlation.
5. Classifies radar targets under evidence-calibrated dark vessel taxonomy.
6. Scores and ranks candidate polluters using explainable multi-factor suspicion scoring.
7. Serializes standardized JSON manifests and RFC 7946 GeoJSON collections.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from core.ais.correlator import AISCorrelator
from core.ais.interpolator import AISTrackInterpolator
from core.ais.mismatch import TemporalMismatchDetector
from core.ais.parser import LocalAISParser
from core.ais.scorer import VesselSuspicionScorer
from core.contracts.ais_contract import AISRecord, AISTrack, InterpolatedAISPosition
from core.contracts.correlation_contract import (
    AISCarriageRequirementStatusEnum,
    AISCorrelationResult,
    CoverageEvidenceStatusEnum,
)
from core.contracts.detection_contract import SARSceneDetections, VesselDetection
from core.contracts.types import BoundingBox, GeoPoint


class AISCorrelationEngine:
    """Unified Phase 4 AIS Correlation Orchestrator."""

    def __init__(
        self,
        correlator: Optional[AISCorrelator] = None,
        interpolator: Optional[AISTrackInterpolator] = None,
        scorer: Optional[VesselSuspicionScorer] = None,
        parser: Optional[LocalAISParser] = None,
    ) -> None:
        """Initialize correlation engine coordinator with domain components."""
        self.correlator = correlator or AISCorrelator()
        self.interpolator = interpolator or AISTrackInterpolator()
        self.scorer = scorer or VesselSuspicionScorer()
        self.parser = parser or LocalAISParser()

    def correlate_scene(
        self,
        detections: Union[SARSceneDetections, Path, str, Dict[str, Any], Sequence[VesselDetection]],
        ais_source: Union[Path, str, Sequence[AISRecord], Sequence[AISTrack], Dict[int, AISTrack]],
        coverage_status: CoverageEvidenceStatusEnum = CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
        sar_scene_time: Optional[datetime] = None,
        carriage_status_lookup: Optional[Dict[str, AISCarriageRequirementStatusEnum]] = None,
        max_association_distance_m: Optional[float] = None,
        enforce_temporal_gate: bool = True,
    ) -> AISCorrelationResult:
        """Execute end-to-end correlation, dark vessel classification, and polluter candidate ranking.

        Args:
            detections: SAR scene detections (SARSceneDetections, file path, dict, or list of VesselDetection).
            ais_source: AIS data source (file path, records, tracks, or dict mapping MMSI to track).
            coverage_status: Evaluated receiver coverage status for the scene.
            sar_scene_time: Optional explicit SAR acquisition timestamp (overrides detections metadata).
            carriage_status_lookup: Optional external lookup of statutory carriage statuses.
            max_association_distance_m: Optional override for spatial association gating radius.
            enforce_temporal_gate: True to enforce strict rejection of disjoint temporal datasets.

        Returns:
            AISCorrelationResult with bipartite matches, dark vessel reports, scored candidates,
            and deterministic priority rankings.
        """
        t0 = time.perf_counter()

        # 1. Normalize SAR Scene Detections
        scene_dets = self._normalize_detections(detections, default_time=sar_scene_time)
        t_sar = sar_scene_time or scene_dets.detection_time
        if t_sar.tzinfo is None:
            t_sar = t_sar.replace(tzinfo=timezone.utc)
        else:
            t_sar = t_sar.astimezone(timezone.utc)

        scene_id = scene_dets.scene_id
        vessels = scene_dets.vessels
        oil_spills = scene_dets.oil_spills
        scene_bbox = scene_dets.bbox

        # 2. Ingest and Normalize AIS Telemetry
        records, tracks_dict = self._normalize_ais_source(ais_source)

        # 3. Temporal Mismatch Gate Defense
        mismatch_report = TemporalMismatchDetector.check_temporal_overlap(
            ais_data=records or list(tracks_dict.values()),
            sar_time=t_sar,
            sar_scene_id=scene_id,
        )

        if enforce_temporal_gate and not mismatch_report.attribution_permitted:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AISCorrelationResult(
                scene_id=scene_id,
                sar_acquisition_time=t_sar,
                matches=[],
                dark_vessels=[],
                unmatched_ais=[],
                correlated_vessels=[],
                priority_ranked_vessels=[],
                total_sar_detections=len(vessels),
                total_sar_vessels=len(vessels),
                total_ais_positions=len(records),
                cooperative_count=0,
                matched_cooperative_vessels=0,
                potential_dark_count=0,
                potential_dark_vessels=0,
                suspected_dark_count=0,
                suspected_dark_vessels=0,
                unverified_target_count=0,
                unmatched_ais_count=0,
                unmatched_ais_targets=0,
                coverage_status=coverage_status,
                attribution_permitted=False,
                execution_time_ms=round(elapsed_ms, 2),
                temporal_mismatch_report=mismatch_report,
                is_synthetic=scene_dets.is_simulated_ground_truth or mismatch_report.is_synthetic,
                is_simulated_correlation=scene_dets.is_simulated_ground_truth or mismatch_report.is_synthetic,
                disclaimer=(
                    "TEMPORAL MISMATCH GUARDRAIL TRIGGERED: AIS telemetry window is disjoint from SAR scene "
                    "acquisition time. Attribution aborted to prevent false accusations against innocent vessels."
                ),
            )

        # 4. Spatio-Temporal Track Interpolation at exact SAR acquisition second
        interpolated_positions = self.interpolator.interpolate_tracks_batch(
            tracks=tracks_dict,
            target_time=t_sar,
        )

        # 5. Spatial-Kinematic Association & Calibrated Dark Vessel Classification
        correlator = self.correlator
        if max_association_distance_m is not None:
            correlator = AISCorrelator(
                max_association_distance_m=max_association_distance_m,
                heading_tolerance_deg=self.correlator.heading_tolerance_deg,
                length_tolerance_ratio=self.correlator.length_tolerance_ratio,
                low_confidence_sar_threshold=self.correlator.low_confidence_sar_threshold,
            )

        raw_result = correlator.correlate(
            sar_detections=vessels,
            interpolated_ais=interpolated_positions,
            scene_bbox=scene_bbox,
            scene_id=scene_id,
            coverage_status=coverage_status,
            mismatch_report=mismatch_report,
            vessel_carriage_requirements=carriage_status_lookup,
        )

        # 6. Multi-Factor Suspicion Scoring & Candidate Polluter Ranking
        correlated_vessels, ranked_vessels = self.scorer.score_and_rank_candidates(
            sar_detections=vessels,
            correlation_result=raw_result,
            oil_spills=oil_spills,
        )

        # 7. Assemble Unified Result Container
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return AISCorrelationResult(
            scene_id=scene_id,
            sar_acquisition_time=t_sar,
            matches=raw_result.matches,
            dark_vessels=raw_result.dark_vessels,
            unmatched_ais=raw_result.unmatched_ais,
            correlated_vessels=correlated_vessels,
            priority_ranked_vessels=ranked_vessels,
            total_sar_detections=len(vessels),
            total_sar_vessels=len(vessels),
            total_ais_positions=len(interpolated_positions),
            cooperative_count=raw_result.cooperative_count,
            matched_cooperative_vessels=raw_result.cooperative_count,
            potential_dark_count=raw_result.potential_dark_count,
            potential_dark_vessels=raw_result.potential_dark_count,
            suspected_dark_count=raw_result.suspected_dark_count,
            suspected_dark_vessels=raw_result.suspected_dark_count,
            unverified_target_count=raw_result.unverified_target_count,
            unmatched_ais_count=raw_result.unmatched_ais_count,
            unmatched_ais_targets=raw_result.unmatched_ais_count,
            coverage_status=coverage_status,
            attribution_permitted=True,
            execution_time_ms=round(elapsed_ms, 2),
            temporal_mismatch_report=mismatch_report,
            is_synthetic=raw_result.is_synthetic,
            is_simulated_correlation=raw_result.is_synthetic,
            disclaimer=raw_result.disclaimer,
        )

    def save_correlation_result(
        self,
        result: AISCorrelationResult,
        output_dir: Union[Path, str],
    ) -> Dict[str, Path]:
        """Serialize correlation manifests and GeoJSON collections for downstream consumers.

        Writes:
        - correlation.json: Full Pydantic domain state.
        - correlated_vessels.geojson: RFC 7946 GeoJSON FeatureCollection of all evaluated vessels with scores.
        - dark_vessels.geojson: RFC 7946 GeoJSON FeatureCollection of dark vessel candidates.

        Args:
            result: AISCorrelationResult to persist.
            output_dir: Destination directory.

        Returns:
            Dictionary mapping artifact names to their absolute file paths.
        """
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        corr_json_path = out_dir / "correlation.json"
        corr_json_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")

        vessels_geojson_path = out_dir / "correlated_vessels.geojson"
        vessels_geojson_path.write_text(
            json.dumps(result.to_correlated_vessels_geojson(), indent=2),
            encoding="utf-8",
        )

        dark_geojson_path = out_dir / "dark_vessels.geojson"
        dark_geojson_path.write_text(
            json.dumps(result.to_dark_vessels_geojson(), indent=2),
            encoding="utf-8",
        )

        return {
            "correlation_json": corr_json_path,
            "correlated_vessels_geojson": vessels_geojson_path,
            "dark_vessels_geojson": dark_geojson_path,
        }

    def _normalize_detections(
        self,
        detections: Union[SARSceneDetections, Path, str, Dict[str, Any], Sequence[VesselDetection]],
        default_time: Optional[datetime] = None,
    ) -> SARSceneDetections:
        """Parse raw detection inputs into a validated SARSceneDetections instance."""
        if isinstance(detections, SARSceneDetections):
            return detections

        if isinstance(detections, (str, Path)):
            p = Path(detections)
            content = json.loads(p.read_text(encoding="utf-8"))
            return SARSceneDetections.model_validate(content)

        if isinstance(detections, dict):
            return SARSceneDetections.model_validate(detections)

        if isinstance(detections, Sequence):
            vessels_list = list(detections)
            t = default_time or datetime.now(timezone.utc)
            scene_id = vessels_list[0].scene_id if (vessels_list and vessels_list[0].scene_id) else "CUSTOM_SCENE"
            is_synth = any(v.is_simulated_ground_truth for v in vessels_list)
            return SARSceneDetections(
                scene_id=scene_id,
                detection_time=t,
                vessels=vessels_list,
                total_vessels=len(vessels_list),
                oil_spills=[],
                is_simulated_ground_truth=is_synth,
            )

        raise ValueError(f"Unsupported detections input type: {type(detections)}")

    def _normalize_ais_source(
        self,
        ais_source: Union[Path, str, Sequence[AISRecord], Sequence[AISTrack], Dict[int, AISTrack]],
    ) -> Tuple[List[AISRecord], Dict[int, AISTrack]]:
        """Parse raw AIS inputs into synchronized records and track collections."""
        if isinstance(ais_source, (str, Path)):
            p = Path(ais_source)
            records = self.parser.parse_file(p)
            tracks = self.parser.parse_tracks(records)
            return records, tracks

        if isinstance(ais_source, dict):
            tracks = dict(ais_source)
            records: List[AISRecord] = []
            for trk in tracks.values():
                records.extend(trk.records)
            return records, tracks

        if isinstance(ais_source, Sequence):
            if not ais_source:
                return [], {}
            if isinstance(ais_source[0], AISTrack):
                tracks = {trk.mmsi: trk for trk in ais_source}  # type: ignore
                records = [r for trk in tracks.values() for r in trk.records]
                return records, tracks
            elif isinstance(ais_source[0], AISRecord):
                records = list(ais_source)  # type: ignore
                tracks = self.parser.parse_tracks(records)
                return records, tracks

        raise ValueError(f"Unsupported ais_source input type: {type(ais_source)}")
