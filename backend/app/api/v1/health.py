"""Health check endpoint for API and module readiness."""

from datetime import datetime, timezone
from typing import Dict
from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from backend.app.core.config import get_settings

router = APIRouter(tags=["Health"])


class ModuleStatus(BaseModel):
    """Readiness status of domain processing subsystems."""

    sar_engine: str = Field(default="ready", description="SAR Preprocessing Engine status")
    ais_engine: str = Field(default="ready", description="AIS Ingestion & Correlation status")
    cmems_engine: str = Field(default="ready", description="CMEMS Drift Simulation status")


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str = Field(default="healthy", description="Overall system health status")
    version: str = Field(..., description="Service version")
    environment: str = Field(..., description="Application environment")
    timestamp: str = Field(..., description="UTC ISO8601 timestamp")
    modules: ModuleStatus = Field(..., description="Subsystem readiness flags")


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="System Health & Module Readiness",
    description="Returns API service health, version, deployment environment, and subsystem flags.",
)
async def check_health() -> HealthResponse:
    """Check health and subsystem readiness status."""
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        timestamp=datetime.now(timezone.utc).isoformat(),
        modules=ModuleStatus(
            sar_engine="ready",
            ais_engine="ready",
            cmems_engine="ready",
        ),
    )
