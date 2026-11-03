"""Detections REST API router providing SAR oil spill & vessel detection, GeoJSON and overlay streaming."""

import json
from pathlib import Path
import time
from typing import Optional
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import FileResponse

from backend.app.core.config import get_settings
from backend.app.core.errors import PipelineExecutionError, ResourceNotFoundError
from backend.app.core.logging import get_logger
from backend.app.schemas.detection_schema import (
    DetectionRunRequest,
    DetectionSummaryResponse,
    OilSpillSummary,
    VesselTargetSummary,
)
from backend.app.services.scene_service import SceneService
from core.contracts.detection_contract import SARSceneDetections
from core.detection.pipeline import SARDetectorPipeline
from core.detection.visualizer import DetectionOverlayGenerator

logger = get_logger("p_senti.backend.api.detections")

router = APIRouter(tags=["Detections"])


def get_scene_service() -> SceneService:
    """Dependency provider for SceneService."""
    return SceneService()


def _get_detection_cache_dir(scenario_key: str) -> Path:
    """Return the processed detection cache directory for a scenario."""
    settings = get_settings()
    cache_dir = settings.processed_data_path / "detections" / scenario_key
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _build_detection_summary_response(
    scenario_key: str,
    detections: SARSceneDetections,
    execution_time_ms: float,
    cached_result_used: bool,
) -> DetectionSummaryResponse:
    """Helper to convert domain detections to API summary response."""
    spills: list[OilSpillSummary] = []
    for s in detections.oil_spills:
        spills.append(
            OilSpillSummary(
                spill_id=s.spill_id,
                confidence=round(s.confidence, 3),
                area_sq_km=round(s.area_sq_km, 4),
                perimeter_km=round(s.perimeter_m / 1000.0, 3) if hasattr(s, "perimeter_m") else None,
                mean_damping_db=round(s.mean_damping_db, 2),
                max_damping_db=round(s.max_damping_db, 2) if s.max_damping_db is not None else None,
                orientation_deg=round(s.orientation_deg, 1) if s.orientation_deg is not None else None,
                is_look_alike=s.is_look_alike_suspect,
                classification=(
                    "Biogenic / Low-Wind Look-Alike" if s.is_look_alike_suspect else "Confirmed Marine Oil Slick"
                ),
                centroid_lat=round(s.centroid_geo.lat, 5) if s.centroid_geo else None,
                centroid_lon=round(s.centroid_geo.lon, 5) if s.centroid_geo else None,
            )
        )

    vessels: list[VesselTargetSummary] = []
    for v in detections.vessels:
        v_id = getattr(v, "detection_id", None) or getattr(v, "vessel_id", "VESSEL")
        vessels.append(
            VesselTargetSummary(
                vessel_id=v_id,
                lat=round(v.location.lat, 5),
                lon=round(v.location.lon, 5),
                estimated_length_m=round(v.estimated_length_m, 1) if v.estimated_length_m else None,
                estimated_width_m=round(v.estimated_width_m, 1) if v.estimated_width_m else None,
                heading_deg=round(v.estimated_heading_deg, 1) if v.estimated_heading_deg is not None else None,
                confidence=round(v.confidence, 3),
            )
        )

    return DetectionSummaryResponse(
        scene_id=detections.scene_id,
        scenario_key=scenario_key,
        spill_count=len(detections.oil_spills),
        total_spill_area_sq_km=round(detections.total_spill_area_sq_km, 4),
        vessel_count=len(detections.vessels),
        execution_time_ms=execution_time_ms,
        cached_result_used=cached_result_used,
        spills=spills,
        vessels=vessels,
        overlay_url=f"/api/v1/detections/{scenario_key}/overlay",
        geojson_url=f"/api/v1/detections/{scenario_key}/geojson",
    )


@router.post(
    "/run",
    response_model=DetectionSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Run or Query SAR Oil Spill & Vessel Detection",
    description=(
        "Executes CFAR vessel target detection and adaptive dark-formation segmentation. "
        "Reuses cached pre-computed products when available unless force_recompute=True."
    ),
)
def run_detection(
    req: DetectionRunRequest,
    scene_service: SceneService = Depends(get_scene_service),
) -> DetectionSummaryResponse:
    """Execute detection or return cached detection results."""
    scenario_key = scene_service._resolve_scenario_key(req.scene_id)
    cache_dir = _get_detection_cache_dir(scenario_key)
    detections_file = cache_dir / "detections.json"

    # Cache reuse check
    if not req.force_recompute and detections_file.exists():
        t0 = time.perf_counter()
        try:
            detections = SARSceneDetections.model_validate_json(detections_file.read_text(encoding="utf-8"))
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            logger.info("Retrieved cached detections for '%s' in %.2f ms", scenario_key, elapsed_ms)
            return _build_detection_summary_response(
                scenario_key=scenario_key,
                detections=detections,
                execution_time_ms=elapsed_ms,
                cached_result_used=True,
            )
        except Exception as e:
            logger.warning("Failed parsing cached detections for '%s': %s. Recomputing...", scenario_key, e)

    # Recomputation path
    t0 = time.perf_counter()
    try:
        ard_scene = scene_service.load_ard_scene(scenario_key)
        pipeline = SARDetectorPipeline()
        detections = pipeline.detect(ard_scene)

        # Persist to cache
        detections_file.write_text(detections.model_dump_json(indent=2), encoding="utf-8")
        (cache_dir / "all_detections.geojson").write_text(
            json.dumps(detections.to_geojson_feature_collection(layer="all"), indent=2), encoding="utf-8"
        )
        (cache_dir / "spills.geojson").write_text(
            json.dumps(detections.to_geojson_feature_collection(layer="spills"), indent=2), encoding="utf-8"
        )
        (cache_dir / "vessels.geojson").write_text(
            json.dumps(detections.to_geojson_feature_collection(layer="vessels"), indent=2), encoding="utf-8"
        )

        overlay_file = cache_dir / "detection_overlay.png"
        DetectionOverlayGenerator.save_overlay_png(
            scene=ard_scene,
            detections=detections,
            output_path=overlay_file,
        )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        logger.info("Computed detections for '%s' in %.2f ms", scenario_key, elapsed_ms)
        return _build_detection_summary_response(
            scenario_key=scenario_key,
            detections=detections,
            execution_time_ms=elapsed_ms,
            cached_result_used=False,
        )
    except ResourceNotFoundError:
        raise
    except Exception as e:
        logger.error("Detection execution failed for '%s': %s", scenario_key, e)
        raise PipelineExecutionError(f"SAR detection pipeline failed for '{scenario_key}': {e}") from e


@router.get(
    "/{scene_id}",
    response_model=DetectionSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Cached Detection Summary",
    description="Returns pre-computed detection summary metrics for a scenario.",
)
def get_detection_summary(
    scene_id: str,
    scene_service: SceneService = Depends(get_scene_service),
) -> DetectionSummaryResponse:
    """Retrieve pre-computed detection summary."""
    scenario_key = scene_service._resolve_scenario_key(scene_id)
    cache_dir = _get_detection_cache_dir(scenario_key)
    detections_file = cache_dir / "detections.json"

    if not detections_file.exists():
        raise ResourceNotFoundError(
            f"Detections not found for scenario '{scenario_key}'. Run detection first via POST /api/v1/detections/run."
        )

    t0 = time.perf_counter()
    try:
        detections = SARSceneDetections.model_validate_json(detections_file.read_text(encoding="utf-8"))
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return _build_detection_summary_response(
            scenario_key=scenario_key,
            detections=detections,
            execution_time_ms=elapsed_ms,
            cached_result_used=True,
        )
    except Exception as e:
        logger.error("Failed reading detections file for '%s': %s", scenario_key, e)
        raise PipelineExecutionError(f"Failed parsing detections for '{scenario_key}': {e}") from e


@router.get(
    "/{scene_id}/overlay",
    response_class=FileResponse,
    status_code=status.HTTP_200_OK,
    summary="Stream Detection Overlay PNG",
    description="Streams false-color radar imagery with overlaid bounding boxes and oil spill contour masks.",
    responses={
        200: {
            "content": {"image/png": {}},
            "description": "False-color detection overlay PNG",
        },
        404: {"description": "Overlay image not found"},
    },
)
def get_detection_overlay(
    scene_id: str,
    scene_service: SceneService = Depends(get_scene_service),
) -> FileResponse:
    """Stream detection overlay image file."""
    scenario_key = scene_service._resolve_scenario_key(scene_id)
    cache_dir = _get_detection_cache_dir(scenario_key)
    overlay_file = cache_dir / "detection_overlay.png"

    if not overlay_file.exists():
        raise ResourceNotFoundError(
            f"Detection overlay image not found for scenario '{scenario_key}'. Run detection first."
        )

    return FileResponse(
        path=overlay_file,
        media_type="image/png",
        filename=f"{scenario_key}_detection_overlay.png",
    )


@router.get(
    "/{scene_id}/geojson",
    status_code=status.HTTP_200_OK,
    summary="Stream Detection GeoJSON Layer",
    description="Streams RFC 7946 GeoJSON FeatureCollection for detections ('all', 'spills', or 'vessels').",
    responses={
        200: {
            "content": {"application/geo+json": {}},
            "description": "RFC 7946 GeoJSON FeatureCollection",
        },
        404: {"description": "GeoJSON layer not found"},
    },
)
def get_detection_geojson(
    scene_id: str,
    layer: str = Query(
        default="all",
        pattern="^(all|spills|vessels)$",
        description="Filter detections layer ('all', 'spills', or 'vessels')",
    ),
    scene_service: SceneService = Depends(get_scene_service),
) -> Response:
    """Stream RFC 7946 GeoJSON FeatureCollection with application/geo+json MIME type."""
    actual_layer = layer if isinstance(layer, str) else "all"
    scenario_key = scene_service._resolve_scenario_key(scene_id)
    cache_dir = _get_detection_cache_dir(scenario_key)

    filename_map = {
        "all": "all_detections.geojson",
        "spills": "spills.geojson",
        "vessels": "vessels.geojson",
    }
    geojson_file = cache_dir / filename_map[actual_layer]

    if not geojson_file.exists():
        raise ResourceNotFoundError(
            f"GeoJSON layer '{actual_layer}' not found for scenario '{scenario_key}'. Run detection first."
        )

    content = geojson_file.read_bytes()
    return Response(
        content=content,
        media_type="application/geo+json",
        headers={"Content-Disposition": f'inline; filename="{scenario_key}_{actual_layer}.geojson"'},
    )
