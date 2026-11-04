"""Unified Investigations REST API router providing end-to-end surveillance orchestration and export serving."""

import json
from pathlib import Path
import re
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import FileResponse

from backend.app.core.errors import (
    ResourceNotFoundError,
    ValidationError,
)
from backend.app.core.logging import get_logger
from backend.app.schemas.investigation_schema import (
    InvestigationCreateRequest,
    InvestigationDetailResponse,
    InvestigationListResponse,
    InvestigationSummaryItem,
)
from backend.app.services.investigation_service import InvestigationService
from backend.app.services.pdf_report_service import PdfReportService
from backend.app.storage.repository import InvestigationRepository

logger = get_logger("p_senti.backend.api.investigations")

router = APIRouter(tags=["Investigations"])

ID_REGEX = re.compile(r"^[a-zA-Z0-9_\-]+$")
ALLOWED_LAYERS = {
    "all_detections",
    "spills",
    "vessels",
    "correlated_vessels",
    "dark_vessels",
    "drift_trajectories",
    "source_compatibility",
}
ALLOWED_IMAGES = {
    "preview",
    "preview.png",
    "detection_overlay",
    "detection_overlay.png",
}


def get_investigation_service() -> InvestigationService:
    """Dependency provider for InvestigationService."""
    return InvestigationService()


def get_investigation_repository() -> InvestigationRepository:
    """Dependency provider for InvestigationRepository."""
    return InvestigationRepository()


def get_pdf_report_service() -> PdfReportService:
    """Dependency provider for PdfReportService."""
    return PdfReportService()


def _sanitize_id(identifier: str, field_name: str = "ID") -> str:
    """Validate identifier against path traversal and dangerous characters."""
    if not identifier or not ID_REGEX.match(identifier):
        raise ValidationError(
            f"Invalid {field_name} format: '{identifier}'. Must be alphanumeric with underscores or hyphens."
        )
    return identifier


@router.post(
    "/run",
    response_model=InvestigationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Execute Unified Surveillance Investigation",
    description=(
        "Executes complete surveillance orchestration in a controlled linear sequence: "
        "SAR Scene -> CFAR & Spill Detection -> AIS Correlation -> Lagrangian Drift Simulation -> Atomic Persistence. "
        "Artifacts are written to staging and promoted atomically to disk and SQLite catalog."
    ),
    responses={
        201: {"description": "Investigation completed and published"},
        404: {"description": "Scene not found in scenario catalog"},
        409: {"description": "Investigation with this ID already exists (overwrite=False)"},
        422: {"description": "Scientific pipeline execution error"},
    },
)
def run_investigation(
    req: InvestigationCreateRequest,
    service: InvestigationService = Depends(get_investigation_service),
) -> InvestigationDetailResponse:
    """Execute end-to-end investigation and publish complete bundle."""
    if req.investigation_id:
        _sanitize_id(req.investigation_id, "investigation_id")

    manifest = service.run_investigation(
        scene_id=req.scene_id,
        investigation_id=req.investigation_id,
        title=req.title,
        wind_speed_mps=req.wind_speed_mps,
        wind_dir_deg=req.wind_dir_deg,
        lookback_hours=req.lookback_hours,
        forecast_hours=req.forecast_hours,
        overwrite=req.overwrite,
    )
    return InvestigationDetailResponse(**manifest)


@router.get(
    "",
    response_model=InvestigationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Persisted Investigations",
    description="Returns paginated list of surveillance investigations with status filtering and summary metrics.",
)
def list_investigations(
    limit: int = Query(default=20, ge=1, le=100, description="Page size limit"),
    offset: int = Query(default=0, ge=0, description="Offset for pagination"),
    status_filter: Optional[str] = Query(
        default=None,
        alias="status",
        description="Filter by lifecycle status ('COMPLETED', 'FAILED', 'PROCESSING')",
    ),
    scene_id: Optional[str] = Query(default=None, description="Filter by SAR scene identifier"),
    repo: InvestigationRepository = Depends(get_investigation_repository),
) -> InvestigationListResponse:
    """Retrieve indexed investigations from SQLite catalog."""
    actual_limit = limit if isinstance(limit, int) else 20
    actual_offset = offset if isinstance(offset, int) else 0
    actual_status = status_filter if isinstance(status_filter, str) else None
    actual_scene_id = scene_id if isinstance(scene_id, str) else None

    rows = repo.list_investigations(
        limit=actual_limit,
        offset=actual_offset,
        status=actual_status,
        scene_id=actual_scene_id,
    )
    total = repo.count_investigations(status=actual_status, scene_id=actual_scene_id)

    items = [
        InvestigationSummaryItem(
            id=r["id"],
            scene_id=r["scene_id"],
            title=r["title"],
            created_at=r["created_at"],
            status=r["status"],
            spills_count=r.get("spills_count", 0),
            vessels_count=r.get("vessels_count", 0),
            dark_vessels_count=r.get("dark_vessels_count", 0),
            top_candidate_mmsi=r.get("top_candidate_mmsi"),
            top_candidate_name=r.get("top_candidate_name"),
            top_candidate_score=r.get("top_candidate_score"),
            error_message=r.get("error_message"),
            is_synthetic=bool(r.get("is_synthetic", 1)),
        )
        for r in rows
    ]
    return InvestigationListResponse(
        investigations=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{investigation_id}",
    response_model=InvestigationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Investigation Details & Manifest",
    description="Returns complete published investigation manifest including all summary metrics and Phase 8 PDF ready data.",
)
def get_investigation(
    investigation_id: str,
    repo: InvestigationRepository = Depends(get_investigation_repository),
) -> InvestigationDetailResponse:
    """Retrieve full investigation manifest."""
    _sanitize_id(investigation_id, "investigation_id")
    manifest = repo.get_investigation_manifest(investigation_id)
    if manifest is None:
        raise ResourceNotFoundError(f"Investigation '{investigation_id}' not found.")
    return InvestigationDetailResponse(**manifest)


@router.get(
    "/{investigation_id}/layers/{layer_name}",
    status_code=status.HTTP_200_OK,
    summary="Stream Persisted GeoJSON Layer",
    description="Streams RFC 7946 GeoJSON FeatureCollection for a specific layer from the investigation bundle.",
    responses={
        200: {
            "content": {"application/geo+json": {}},
            "description": "RFC 7946 GeoJSON FeatureCollection",
        },
        400: {"description": "Invalid layer name or path traversal attempt"},
        404: {"description": "Investigation or layer not found"},
    },
)
def get_investigation_layer(
    investigation_id: str,
    layer_name: str,
    repo: InvestigationRepository = Depends(get_investigation_repository),
) -> Response:
    """Stream RFC 7946 GeoJSON FeatureCollection with application/geo+json MIME type."""
    _sanitize_id(investigation_id, "investigation_id")

    # Path traversal protection: whitelist check
    norm_layer = layer_name.lower().removesuffix(".geojson")
    if norm_layer not in ALLOWED_LAYERS:
        raise ValidationError(
            f"Invalid layer name '{layer_name}'. Allowed layers: {sorted(list(ALLOWED_LAYERS))}"
        )

    layer_data = repo.get_investigation_layer(investigation_id, norm_layer)
    if layer_data is None:
        raise ResourceNotFoundError(
            f"GeoJSON layer '{norm_layer}' not found for investigation '{investigation_id}'."
        )

    content = json.dumps(layer_data, indent=2).encode("utf-8")
    return Response(
        content=content,
        media_type="application/geo+json",
        headers={"Content-Disposition": f'inline; filename="{investigation_id}_{norm_layer}.geojson"'},
    )


@router.get(
    "/{investigation_id}/images/{image_name}",
    response_class=FileResponse,
    status_code=status.HTTP_200_OK,
    summary="Stream Stored Preview or Overlay Image",
    description="Streams 8-bit false-color radar preview or detection overlay PNG from the investigation bundle.",
    responses={
        200: {
            "content": {"image/png": {}},
            "description": "PNG image file stream",
        },
        400: {"description": "Invalid image name or path traversal attempt"},
        404: {"description": "Investigation or image not found"},
    },
)
def get_investigation_image(
    investigation_id: str,
    image_name: str,
    repo: InvestigationRepository = Depends(get_investigation_repository),
) -> FileResponse:
    """Stream PNG image file response with path traversal security."""
    _sanitize_id(investigation_id, "investigation_id")

    # Path traversal protection: whitelist check
    if image_name not in ALLOWED_IMAGES:
        raise ValidationError(
            f"Invalid image name '{image_name}'. Allowed images: preview, detection_overlay"
        )

    image_path = repo.get_investigation_image_path(investigation_id, image_name)
    if image_path is None or not image_path.exists():
        raise ResourceNotFoundError(
            f"Image '{image_name}' not found for investigation '{investigation_id}'."
        )

    clean_name = image_name if image_name.endswith(".png") else f"{image_name}.png"
    return FileResponse(
        path=image_path,
        media_type="image/png",
        filename=f"{investigation_id}_{clean_name}",
    )


@router.get(
    "/{investigation_id}/report.pdf",
    response_class=FileResponse,
    status_code=status.HTTP_200_OK,
    summary="Download PDF Evidence Dossier",
    description=(
        "Generates, caches, and streams a publication-quality multi-page PDF evidence report using ReportLab. "
        "Strictly includes executive summary, sensor metadata, slick characterizations, AIS correlation catalogs, "
        "Lagrangian drift compatibility rankings, visual satellite overlays, and scientific/legal disclaimers."
    ),
    responses={
        200: {
            "content": {"application/pdf": {}},
            "description": "ReportLab binary PDF evidence dossier",
        },
        400: {"description": "Invalid investigation ID format or path traversal attempt"},
        404: {"description": "Investigation not found"},
    },
)
def download_investigation_pdf(
    investigation_id: str,
    force_recompute: bool = Query(default=False, description="If True, re-compiles the PDF even if cached"),
    repo: InvestigationRepository = Depends(get_investigation_repository),
    pdf_service: PdfReportService = Depends(get_pdf_report_service),
) -> FileResponse:
    """Compile and stream the ReportLab PDF evidence report with caching."""
    _sanitize_id(investigation_id, "investigation_id")

    manifest = repo.get_investigation_manifest(investigation_id)
    if manifest is None:
        raise ResourceNotFoundError(f"Investigation '{investigation_id}' not found.")

    inv_dir = repo.get_investigation_dir(investigation_id)

    # Check cache if force_recompute is False
    pdf_path = repo.get_investigation_pdf_path(investigation_id)
    if pdf_path is None or force_recompute:
        pdf_bytes = pdf_service.generate_pdf(manifest, investigation_dir=inv_dir)
        pdf_path = repo.save_investigation_pdf(investigation_id, pdf_bytes)

    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"{investigation_id}_evidence_dossier.pdf",
        headers={
            "Content-Disposition": f'inline; filename="{investigation_id}_evidence_dossier.pdf"',
        },
    )


@router.delete(
    "/{investigation_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete Investigation",
    description="Cascading deletion removing SQLite metadata record and filesystem bundle directory.",
    responses={
        200: {"description": "Investigation deleted successfully"},
        404: {"description": "Investigation not found"},
    },
)
def delete_investigation(
    investigation_id: str,
    repo: InvestigationRepository = Depends(get_investigation_repository),
) -> Dict[str, Any]:
    """Cascading deletion of investigation metadata and artifacts."""
    _sanitize_id(investigation_id, "investigation_id")
    deleted = repo.delete_investigation(investigation_id)
    if not deleted:
        raise ResourceNotFoundError(f"Investigation '{investigation_id}' not found.")
    return {
        "deleted": True,
        "investigation_id": investigation_id,
        "message": f"Investigation '{investigation_id}' and all associated artifacts removed successfully.",
    }
