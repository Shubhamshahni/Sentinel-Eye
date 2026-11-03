"""Ocean Drift REST API router providing forward/backward trajectory simulation and GeoJSON streaming."""

import json
from pathlib import Path
import time
from typing import Any, List, Optional
from fastapi import APIRouter, Depends, Query, Response, status

from backend.app.core.config import get_settings
from backend.app.core.errors import PipelineExecutionError, ResourceNotFoundError
from backend.app.core.logging import get_logger
from backend.app.schemas.drift_schema import (
    DriftRunRequest,
    DriftSummaryResponse,
    VesselCompatibilitySummary,
)
from backend.app.services.scene_service import SceneService
from core.ais.engine import AISCorrelationEngine
from core.ais.synthetic import SyntheticAISFixtureGenerator
from core.contracts.correlation_contract import (
    AISCorrelationResult,
    CoverageEvidenceStatusEnum,
)
from core.contracts.detection_contract import SARSceneDetections
from core.contracts.drift_contract import (
    OceanDriftResult,
    VesselDriftCompatibility,
    WindVector,
)
from core.detection.pipeline import SARDetectorPipeline
from core.drift.engine import OceanDriftEngine

logger = get_logger("p_senti.backend.api.drift")

router = APIRouter(tags=["Ocean Drift"])


def get_scene_service() -> SceneService:
    """Dependency provider for SceneService."""
    return SceneService()


def _get_drift_cache_dir(scenario_key: str) -> Path:
    """Return the processed drift cache directory for a scenario."""
    settings = get_settings()
    cache_dir = settings.processed_data_path / "drift" / scenario_key
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _build_vessel_compatibility_summary(v: VesselDriftCompatibility) -> VesselCompatibilitySummary:
    """Convert domain vessel drift compatibility item to API summary item."""
    tier_val = v.compatibility_tier.value if hasattr(v.compatibility_tier, "value") else str(v.compatibility_tier)
    return VesselCompatibilitySummary(
        vessel_id=v.vessel_id,
        mmsi=str(v.mmsi) if v.mmsi is not None else None,
        vessel_name=v.vessel_name or "UNKNOWN",
        cpa_distance_km=round(v.cpa_distance_km, 3) if v.cpa_distance_km is not None else None,
        joint_uncertainty_km=round(v.joint_uncertainty_km, 3) if v.joint_uncertainty_km is not None else None,
        normalized_uncertainty_ratio=(
            round(v.cpa_normalized_ratio, 2) if v.cpa_normalized_ratio is not None else None
        ),
        drift_compatibility_score=(
            round(v.drift_compatibility_score, 1) if v.drift_compatibility_score is not None else None
        ),
        compatibility_tier=tier_val,
        suspicion_priority_score=(
            round(v.instantaneous_suspicion_score, 1) if v.instantaneous_suspicion_score is not None else None
        ),
        combined_priority_score=(
            round(v.combined_investigative_score, 1) if v.combined_investigative_score is not None else None
        ),
    )


def _build_drift_summary_response(
    scenario_key: str,
    drift_result: OceanDriftResult,
    execution_time_ms: float,
    cached_result_used: bool,
) -> DriftSummaryResponse:
    """Helper to convert domain drift result to API response."""
    ranked = drift_result.ranked_by_combined_priority or drift_result.vessel_compatibilities
    ranked_summaries = [_build_vessel_compatibility_summary(v) for v in ranked]
    top_cand = ranked_summaries[0] if ranked_summaries else None

    forward_steps = len(drift_result.forward_trajectory.steps) if drift_result.forward_trajectory else 0
    backward_zones = (
        len(drift_result.backward_simulation.origin_zones) if drift_result.backward_simulation else 0
    )

    return DriftSummaryResponse(
        simulation_id=drift_result.simulation_id,
        scene_id=drift_result.scene_id,
        scenario_key=scenario_key,
        spill_id=drift_result.spill_id,
        forward_steps=forward_steps,
        backward_origin_zones_count=backward_zones,
        execution_time_ms=execution_time_ms,
        cached_result_used=cached_result_used,
        top_candidate=top_cand,
        ranked_candidates=ranked_summaries,
        geojson_trajectories_url=f"/api/v1/drift/{scenario_key}/geojson?layer=drift_trajectories",
        geojson_compatibility_url=f"/api/v1/drift/{scenario_key}/geojson?layer=source_compatibility",
    )


def _get_or_compute_prerequisites(
    scenario_key: str, scene_service: SceneService
) -> tuple[SARSceneDetections, AISCorrelationResult, Any]:
    """Ensure detections and correlation results are available for drift simulation."""
    settings = get_settings()
    det_file = settings.processed_data_path / "detections" / scenario_key / "detections.json"
    if det_file.exists():
        try:
            detections = SARSceneDetections.model_validate_json(det_file.read_text(encoding="utf-8"))
        except Exception:
            ard_scene = scene_service.load_ard_scene(scenario_key)
            detections = SARDetectorPipeline().detect(ard_scene)
    else:
        ard_scene = scene_service.load_ard_scene(scenario_key)
        detections = SARDetectorPipeline().detect(ard_scene)

    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name=scenario_key,
        base_time=detections.detection_time,
        duration_minutes=120.0,
        sample_interval_seconds=180.0,
        include_silent_gap=False,
    )

    corr_file = settings.processed_data_path / "correlation" / scenario_key / "correlation.json"
    if corr_file.exists():
        try:
            corr_result = AISCorrelationResult.model_validate_json(corr_file.read_text(encoding="utf-8"))
        except Exception:
            engine = AISCorrelationEngine()
            corr_result = engine.correlate_scene(
                detections=detections,
                ais_source=tracks,
                coverage_status=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
            )
    else:
        engine = AISCorrelationEngine()
        corr_result = engine.correlate_scene(
            detections=detections,
            ais_source=tracks,
            coverage_status=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
        )

    return detections, corr_result, tracks


@router.post(
    "/run",
    response_model=DriftSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Run or Query Ocean Drift Simulation",
    description=(
        "Executes 4th-order Runge-Kutta Lagrangian forward trajectory forecasting, "
        "Monte Carlo reverse-time origin zone reconstruction, and vessel CPA compatibility ranking. "
        "Reuses cached results when available unless force_recompute=True."
    ),
)
def run_drift(
    req: DriftRunRequest,
    scene_service: SceneService = Depends(get_scene_service),
) -> DriftSummaryResponse:
    """Execute drift simulation or return cached drift results."""
    scenario_key = scene_service._resolve_scenario_key(req.scene_id)
    cache_dir = _get_drift_cache_dir(scenario_key)
    drift_file = cache_dir / "drift.json"

    # Cache reuse check
    if not req.force_recompute and drift_file.exists():
        t0 = time.perf_counter()
        try:
            drift_result = OceanDriftResult.model_validate_json(drift_file.read_text(encoding="utf-8"))
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            logger.info("Retrieved cached drift simulation for '%s' in %.2f ms", scenario_key, elapsed_ms)
            return _build_drift_summary_response(
                scenario_key=scenario_key,
                drift_result=drift_result,
                execution_time_ms=elapsed_ms,
                cached_result_used=True,
            )
        except Exception as e:
            logger.warning("Failed parsing cached drift for '%s': %s. Recomputing...", scenario_key, e)

    # Recomputation path
    t0 = time.perf_counter()
    try:
        detections, corr_result, tracks = _get_or_compute_prerequisites(scenario_key, scene_service)

        wind_vector = WindVector(speed_mps=req.wind_speed_mps, direction_from_deg=req.wind_dir_deg)
        drift_engine = OceanDriftEngine()
        drift_result = drift_engine.simulate_scene_drift(
            detections=detections,
            correlation=corr_result,
            ais_tracks=tracks,
            wind=wind_vector,
            lookback_hours=req.lookback_hours,
            forecast_hours=req.forecast_hours,
        )

        # Persist to cache
        drift_file.write_text(drift_result.model_dump_json(indent=2), encoding="utf-8")
        (cache_dir / "drift_trajectories.geojson").write_text(
            json.dumps(drift_result.to_geojson_trajectories(), indent=2), encoding="utf-8"
        )
        (cache_dir / "source_compatibility.geojson").write_text(
            json.dumps(drift_result.to_geojson_compatibility(), indent=2), encoding="utf-8"
        )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        logger.info("Computed drift simulation for '%s' in %.2f ms", scenario_key, elapsed_ms)
        return _build_drift_summary_response(
            scenario_key=scenario_key,
            drift_result=drift_result,
            execution_time_ms=elapsed_ms,
            cached_result_used=False,
        )
    except ResourceNotFoundError:
        raise
    except Exception as e:
        logger.error("Drift simulation failed for '%s': %s", scenario_key, e)
        raise PipelineExecutionError(f"Ocean drift engine failed for '{scenario_key}': {e}") from e


@router.get(
    "/{scene_id}",
    response_model=DriftSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Cached Ocean Drift Simulation Summary",
    description="Returns pre-computed drift simulation summary metrics for a scenario.",
)
def get_drift_summary(
    scene_id: str,
    scene_service: SceneService = Depends(get_scene_service),
) -> DriftSummaryResponse:
    """Retrieve pre-computed drift simulation summary."""
    scenario_key = scene_service._resolve_scenario_key(scene_id)
    cache_dir = _get_drift_cache_dir(scenario_key)
    drift_file = cache_dir / "drift.json"

    if not drift_file.exists():
        raise ResourceNotFoundError(
            f"Drift simulation results not found for scenario '{scenario_key}'. Run drift simulation first via POST /api/v1/drift/run."
        )

    t0 = time.perf_counter()
    try:
        drift_result = OceanDriftResult.model_validate_json(drift_file.read_text(encoding="utf-8"))
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return _build_drift_summary_response(
            scenario_key=scenario_key,
            drift_result=drift_result,
            execution_time_ms=elapsed_ms,
            cached_result_used=True,
        )
    except Exception as e:
        logger.error("Failed reading drift file for '%s': %s", scenario_key, e)
        raise PipelineExecutionError(f"Failed parsing drift results for '{scenario_key}': {e}") from e


@router.get(
    "/{scene_id}/geojson",
    status_code=status.HTTP_200_OK,
    summary="Stream Drift GeoJSON Layer",
    description="Streams RFC 7946 GeoJSON FeatureCollection for 'drift_trajectories' or 'source_compatibility'.",
    responses={
        200: {
            "content": {"application/geo+json": {}},
            "description": "RFC 7946 GeoJSON FeatureCollection",
        },
        404: {"description": "GeoJSON layer not found"},
    },
)
def get_drift_geojson(
    scene_id: str,
    layer: str = Query(
        default="drift_trajectories",
        pattern="^(drift_trajectories|source_compatibility)$",
        description="Filter drift layer ('drift_trajectories' or 'source_compatibility')",
    ),
    scene_service: SceneService = Depends(get_scene_service),
) -> Response:
    """Stream RFC 7946 GeoJSON FeatureCollection with application/geo+json MIME type."""
    actual_layer = layer if isinstance(layer, str) else "drift_trajectories"
    scenario_key = scene_service._resolve_scenario_key(scene_id)
    cache_dir = _get_drift_cache_dir(scenario_key)

    filename_map = {
        "drift_trajectories": "drift_trajectories.geojson",
        "source_compatibility": "source_compatibility.geojson",
    }
    geojson_file = cache_dir / filename_map[actual_layer]

    if not geojson_file.exists():
        raise ResourceNotFoundError(
            f"GeoJSON layer '{actual_layer}' not found for scenario '{scenario_key}'. Run drift simulation first."
        )

    content = geojson_file.read_bytes()
    return Response(
        content=content,
        media_type="application/geo+json",
        headers={"Content-Disposition": f'inline; filename="{scenario_key}_{actual_layer}.geojson"'},
    )
