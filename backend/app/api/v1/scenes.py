"""Scenes REST API router providing scenario catalog discovery and preview streaming."""

from typing import Optional
from fastapi import APIRouter, Depends, status
from fastapi.responses import FileResponse

from backend.app.core.errors import ResourceNotFoundError
from backend.app.schemas.scene_schema import (
    SceneBoundingBox,
    SceneDetailResponse,
    SceneListResponse,
    SceneSummary,
)
from backend.app.services.scene_service import SceneService

router = APIRouter(tags=["Scenes"])


def get_scene_service() -> SceneService:
    """Dependency provider for SceneService."""
    return SceneService()


@router.get(
    "",
    response_model=SceneListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Canonical SAR Surveillance Scenarios",
    description="Returns all canonical synthetic SAR surveillance scenarios available for analysis.",
)
def list_scenes(
    scene_service: SceneService = Depends(get_scene_service),
) -> SceneListResponse:
    """Retrieve catalog of available canonical SAR surveillance scenarios."""
    scenes_raw = scene_service.list_scenes()
    summaries = [
        SceneSummary(
            scenario_key=s["scenario_key"],
            scene_id=s["scene_id"],
            name=s["name"],
            center_lat=s["center_lat"],
            center_lon=s["center_lon"],
            dimensions=s["dimensions"],
            pixel_spacing_m=s["pixel_spacing_m"],
            sea_state=s["sea_state"],
            has_land=s["has_land"],
            preview_available=s.get("preview_available", True),
            ard_materialized=s.get("ard_materialized", True),
            preview_endpoint=s.get("preview_endpoint", f"/api/v1/scenes/{s['scenario_key']}/preview"),
        )
        for s in scenes_raw
    ]
    return SceneListResponse(scenes=summaries, total=len(summaries))


@router.get(
    "/{scene_id}",
    response_model=SceneDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get SAR Scenario Details",
    description="Returns detailed parameters, geographic bounds, and dimensions for a specific scenario.",
)
def get_scene(
    scene_id: str,
    scene_service: SceneService = Depends(get_scene_service),
) -> SceneDetailResponse:
    """Retrieve detailed metadata for a specific scenario identifier or key."""
    s = scene_service.get_scene(scene_id)
    bbox_dict = s.get("bbox", {})
    return SceneDetailResponse(
        scenario_key=s["scenario_key"],
        scene_id=s["scene_id"],
        name=s["name"],
        center_lat=s["center_lat"],
        center_lon=s["center_lon"],
        dimensions=s["dimensions"],
        pixel_spacing_m=s["pixel_spacing_m"],
        sea_state=s["sea_state"],
        has_land=s["has_land"],
        preview_available=s.get("preview_available", True),
        ard_materialized=s.get("ard_materialized", True),
        preview_endpoint=s.get("preview_endpoint", f"/api/v1/scenes/{s['scenario_key']}/preview"),
        bbox=SceneBoundingBox(
            min_lat=bbox_dict.get("min_lat", s["center_lat"] - 0.05),
            min_lon=bbox_dict.get("min_lon", s["center_lon"] - 0.05),
            max_lat=bbox_dict.get("max_lat", s["center_lat"] + 0.05),
            max_lon=bbox_dict.get("max_lon", s["center_lon"] + 0.05),
        ),
        acquisition_time=s.get("acquisition_time"),
        satellite="Sentinel-1",
        mode="IW GRDH",
        polarization="VV / VH",
    )


@router.get(
    "/{scene_id}/preview",
    response_class=FileResponse,
    status_code=status.HTTP_200_OK,
    summary="Stream Scenario Preview PNG",
    description="Streams 8-bit false-color radar backscatter preview image.",
    responses={
        200: {
            "content": {"image/png": {}},
            "description": "8-bit false-color radar backscatter preview PNG",
        },
        404: {"description": "Scene or preview image not found"},
    },
)
def get_scene_preview(
    scene_id: str,
    scene_service: SceneService = Depends(get_scene_service),
) -> FileResponse:
    """Stream 8-bit false-color preview image file."""
    preview_path = scene_service.get_scene_preview_path(scene_id)
    return FileResponse(
        path=preview_path,
        media_type="image/png",
        filename=f"{scene_id}_preview.png",
    )
