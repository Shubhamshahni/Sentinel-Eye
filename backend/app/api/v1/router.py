"""V1 API router aggregating all v1 sub-routers."""

from fastapi import APIRouter
from backend.app.api.v1.health import router as health_router

api_v1_router = APIRouter()

# Register sub-routers
api_v1_router.include_router(health_router, prefix="")
