"""V1 API router aggregating all v1 sub-routers."""

from fastapi import APIRouter

from backend.app.api.v1.correlation import router as correlation_router
from backend.app.api.v1.detections import router as detections_router
from backend.app.api.v1.drift import router as drift_router
from backend.app.api.v1.health import router as health_router
from backend.app.api.v1.investigations import router as investigations_router
from backend.app.api.v1.scenes import router as scenes_router

api_v1_router = APIRouter()

# Register sub-routers
api_v1_router.include_router(health_router, prefix="")
api_v1_router.include_router(scenes_router, prefix="/scenes")
api_v1_router.include_router(detections_router, prefix="/detections")
api_v1_router.include_router(correlation_router, prefix="/correlation")
api_v1_router.include_router(drift_router, prefix="/drift")
api_v1_router.include_router(investigations_router, prefix="/investigations")
