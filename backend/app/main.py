"""FastAPI application entrypoint for P-Senti."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1.router import api_v1_router
from backend.app.core.config import get_settings
from backend.app.core.errors import (
    PSentiException,
    generic_exception_handler,
    psenti_exception_handler,
)
from backend.app.core.logging import configure_logging, get_logger

logger = get_logger("p_senti.backend")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan context manager handling startup and shutdown events."""
    configure_logging()
    settings = get_settings()
    logger.info("Initializing %s v%s in [%s] mode...", settings.APP_NAME, settings.APP_VERSION, settings.APP_ENV)
    logger.info("Root Base Directory: %s", settings.base_dir)
    logger.info("Data Storage Directory: %s", settings.data_path)
    
    yield

    logger.info("Shutting down %s application cleanly.", settings.APP_NAME)


def create_application() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    app = FastAPI(
        title="P-Senti API",
        description="Maritime Surveillance & Ocean Intelligence System (Sentinel Eye v1.0)",
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # CORS Middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Custom Exception Handlers
    app.add_exception_handler(PSentiException, psenti_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # Register Routers
    app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)

    @app.get("/", tags=["Root"])
    async def root():
        """Service information and API documentation link."""
        return {
            "name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "description": "Full-Stack Maritime Surveillance & Ocean Intelligence System",
            "docs": "/docs",
            "health": f"{settings.API_V1_PREFIX}/health",
        }

    return app


app = create_application()
