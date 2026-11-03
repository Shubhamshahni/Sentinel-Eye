"""AIS Correlation REST API router providing dark vessel detection and GeoJSON streaming."""

import json
from pathlib import Path
import time
from typing import Any, List, Optional
from fastapi import APIRouter, Depends, Query, Response, status

from backend.app.core.config import get_settings
from backend.app.core.errors import PipelineExecutionError, ResourceNotFoundError
from backend.app.core.logging import get_logger
from backend.app.schemas.correlation_schema import (
    CorrelatedVesselSummary,
    CorrelationRunRequest,
    CorrelationSummaryResponse,
    SuspicionScoreBreakdown,
)
from backend.app.services.scene_service import SceneService
from core.ais.engine import AISCorrelationEngine
from core.ais.synthetic import SyntheticAISFixtureGenerator
from core.contracts.correlation_contract import (
    AISCorrelationResult,
    CoverageEvidenceStatusEnum,
)
from core.contracts.detection_contract import SARSceneDetections
from core.detection.pipeline import SARDetectorPipeline

logger = get_logger("p_senti.backend.api.correlation")

router = APIRouter(tags=["AIS Correlation"])


def get_scene_service() -> SceneService:
    """Dependency provider for SceneService."""
    return SceneService()


def _get_correlation_cache_dir(scenario_key: str) -> Path:
    """Return the processed correlation cache directory for a scenario."""
    settings = get_settings()
    cache_dir = settings.processed_data_path / "correlation" / scenario_key
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _build_correlated_vessel_summary(v: Any) -> CorrelatedVesselSummary:
    """Convert domain vessel correlation item to API summary item."""
    prio = getattr(v, "priority", None)
    carriage_val = getattr(v, "carriage_status", getattr(v, "carriage_requirement", "UNDETERMINED"))
    carriage_str = carriage_val.value if hasattr(carriage_val, "value") else str(carriage_val)

    class_val = getattr(v, "classification", "UNKNOWN")
    class_str = class_val.value if hasattr(class_val, "value") else str(class_val)

    alignment_val = getattr(v, "heading_alignment_delta_deg", None)
    dist_val = getattr(v, "distance_to_spill_km", None)

    scores = SuspicionScoreBreakdown(
        proximity=round(prio.proximity_score, 1) if prio else 0.0,
        alignment=round(prio.alignment_score, 1) if prio else 0.0,
        transponder=round(prio.transponder_status_score, 1) if prio else 0.0,
        capability=round(prio.vessel_capability_score, 1) if prio else 0.0,
        total_suspicion=round(prio.total_score, 1) if prio else 0.0,
    )

    tier_str = prio.priority_level.value if prio and hasattr(prio.priority_level, "value") else "UNKNOWN"

    return CorrelatedVesselSummary(
        vessel_id=v.vessel_id,
        mmsi=str(v.mmsi) if v.mmsi else "NON-REPORTING",
        vessel_name=v.vessel_name or "UNKNOWN",
        vessel_type=v.vessel_type or "UNKNOWN",
        classification=class_str,
        carriage_obligation=carriage_str,
        distance_to_spill_km=round(dist_val, 2) if dist_val is not None else None,
        alignment_delta_deg=round(alignment_val, 1) if alignment_val is not None else None,
        scores=scores,
        investigative_tier=tier_str,
    )


def _build_correlation_summary_response(
    scenario_key: str,
    corr_result: AISCorrelationResult,
    execution_time_ms: float,
    cached_result_used: bool,
) -> CorrelationSummaryResponse:
    """Helper to convert domain correlation result to API response."""
    vessel_items = corr_result.priority_ranked_vessels or getattr(corr_result, "correlated_vessels", [])
    summaries = [_build_correlated_vessel_summary(v) for v in vessel_items]

    top_candidate = summaries[0] if summaries else None

    return CorrelationSummaryResponse(
        scene_id=corr_result.scene_id,
        scenario_key=scenario_key,
        matched_vessels_count=len(corr_result.matches),
        dark_vessels_count=len(corr_result.dark_vessels),
        cached_result_used=cached_result_used,
        execution_time_ms=execution_time_ms,
        top_candidate=top_candidate,
        correlated_vessels=summaries,
        geojson_url=f"/api/v1/correlation/{scenario_key}/geojson",
    )


def _get_or_compute_detections(scenario_key: str, scene_service: SceneService) -> SARSceneDetections:
    """Retrieve existing detections or execute detector pipeline if absent."""
    settings = get_settings()
    det_file = settings.processed_data_path / "detections" / scenario_key / "detections.json"
    if det_file.exists():
        try:
            return SARSceneDetections.model_validate_json(det_file.read_text(encoding="utf-8"))
        except Exception:
            pass

    ard_scene = scene_service.load_ard_scene(scenario_key)
    pipeline = SARDetectorPipeline()
    return pipeline.detect(ard_scene)


@router.post(
    "/run",
    response_model=CorrelationSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Run or Query AIS Correlation",
    description=(
        "Executes synchronized AIS telemetry ingestion, temporal gating, bipartite matching, "
        "and suspicion scoring. Reuses cached results when available unless force_recompute=True."
    ),
)
def run_correlation(
    req: CorrelationRunRequest,
    scene_service: SceneService = Depends(get_scene_service),
) -> CorrelationSummaryResponse:
    """Execute AIS correlation or return cached correlation results."""
    scenario_key = scene_service._resolve_scenario_key(req.scene_id)
    cache_dir = _get_correlation_cache_dir(scenario_key)
    corr_file = cache_dir / "correlation.json"

    # Cache reuse check
    if not req.force_recompute and corr_file.exists():
        t0 = time.perf_counter()
        try:
            corr_result = AISCorrelationResult.model_validate_json(corr_file.read_text(encoding="utf-8"))
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            logger.info("Retrieved cached AIS correlation for '%s' in %.2f ms", scenario_key, elapsed_ms)
            return _build_correlation_summary_response(
                scenario_key=scenario_key,
                corr_result=corr_result,
                execution_time_ms=elapsed_ms,
                cached_result_used=True,
            )
        except Exception as e:
            logger.warning("Failed parsing cached correlation for '%s': %s. Recomputing...", scenario_key, e)

    # Recomputation path
    t0 = time.perf_counter()
    try:
        detections = _get_or_compute_detections(scenario_key, scene_service)

        try:
            cov_enum = CoverageEvidenceStatusEnum(req.coverage_status)
        except ValueError:
            cov_enum = CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE

        tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
            scenario_name=scenario_key,
            base_time=detections.detection_time,
            duration_minutes=120.0,
            sample_interval_seconds=180.0,
            include_silent_gap=False,
        )

        engine = AISCorrelationEngine()
        corr_result = engine.correlate_scene(
            detections=detections,
            ais_source=tracks,
            coverage_status=cov_enum,
            max_association_distance_m=req.max_association_distance_m,
        )

        # Persist to cache
        corr_file.write_text(corr_result.model_dump_json(indent=2), encoding="utf-8")
        (cache_dir / "correlated_vessels.geojson").write_text(
            json.dumps(corr_result.to_geojson_feature_collection(), indent=2), encoding="utf-8"
        )
        (cache_dir / "dark_vessels.geojson").write_text(
            json.dumps(corr_result.to_dark_vessels_geojson(), indent=2), encoding="utf-8"
        )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        logger.info("Computed AIS correlation for '%s' in %.2f ms", scenario_key, elapsed_ms)
        return _build_correlation_summary_response(
            scenario_key=scenario_key,
            corr_result=corr_result,
            execution_time_ms=elapsed_ms,
            cached_result_used=False,
        )
    except ResourceNotFoundError:
        raise
    except Exception as e:
        logger.error("AIS correlation failed for '%s': %s", scenario_key, e)
        raise PipelineExecutionError(f"AIS correlation engine failed for '{scenario_key}': {e}") from e


@router.get(
    "/{scene_id}",
    response_model=CorrelationSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Cached AIS Correlation Summary",
    description="Returns pre-computed AIS correlation summary metrics for a scenario.",
)
def get_correlation_summary(
    scene_id: str,
    scene_service: SceneService = Depends(get_scene_service),
) -> CorrelationSummaryResponse:
    """Retrieve pre-computed AIS correlation summary."""
    scenario_key = scene_service._resolve_scenario_key(scene_id)
    cache_dir = _get_correlation_cache_dir(scenario_key)
    corr_file = cache_dir / "correlation.json"

    if not corr_file.exists():
        raise ResourceNotFoundError(
            f"Correlation results not found for scenario '{scenario_key}'. Run correlation first via POST /api/v1/correlation/run."
        )

    t0 = time.perf_counter()
    try:
        corr_result = AISCorrelationResult.model_validate_json(corr_file.read_text(encoding="utf-8"))
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return _build_correlation_summary_response(
            scenario_key=scenario_key,
            corr_result=corr_result,
            execution_time_ms=elapsed_ms,
            cached_result_used=True,
        )
    except Exception as e:
        logger.error("Failed reading correlation file for '%s': %s", scenario_key, e)
        raise PipelineExecutionError(f"Failed parsing correlation results for '{scenario_key}': {e}") from e


@router.get(
    "/{scene_id}/geojson",
    status_code=status.HTTP_200_OK,
    summary="Stream AIS Correlation GeoJSON Layer",
    description="Streams RFC 7946 GeoJSON FeatureCollection for 'correlated_vessels' or 'dark_vessels'.",
    responses={
        200: {
            "content": {"application/geo+json": {}},
            "description": "RFC 7946 GeoJSON FeatureCollection",
        },
        404: {"description": "GeoJSON layer not found"},
    },
)
def get_correlation_geojson(
    scene_id: str,
    layer: str = Query(
        default="correlated_vessels",
        pattern="^(correlated_vessels|dark_vessels)$",
        description="Filter correlation layer ('correlated_vessels' or 'dark_vessels')",
    ),
    scene_service: SceneService = Depends(get_scene_service),
) -> Response:
    """Stream RFC 7946 GeoJSON FeatureCollection with application/geo+json MIME type."""
    actual_layer = layer if isinstance(layer, str) else "correlated_vessels"
    scenario_key = scene_service._resolve_scenario_key(scene_id)
    cache_dir = _get_correlation_cache_dir(scenario_key)

    filename_map = {
        "correlated_vessels": "correlated_vessels.geojson",
        "dark_vessels": "dark_vessels.geojson",
    }
    geojson_file = cache_dir / filename_map[actual_layer]

    if not geojson_file.exists():
        raise ResourceNotFoundError(
            f"GeoJSON layer '{actual_layer}' not found for scenario '{scenario_key}'. Run correlation first."
        )

    content = geojson_file.read_bytes()
    return Response(
        content=content,
        media_type="application/geo+json",
        headers={"Content-Disposition": f'inline; filename="{scenario_key}_{actual_layer}.geojson"'},
    )
