"""Domain exception classes and FastAPI error response handlers."""

from typing import Any, Dict, Optional
from fastapi import Request, status
from fastapi.responses import JSONResponse

from core.errors import (
    DataIngestionError as CoreDataIngestionError,
    PSentiDomainError,
    ValidationError as CoreValidationError,
)


class PSentiException(PSentiDomainError):
    """Base exception for all P-Senti domain errors."""

    def __init__(
        self,
        message: str,
        code: str = "INTERNAL_ERROR",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message, details)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class DataIngestionError(PSentiException, CoreDataIngestionError):
    """Raised when ingestion of SAR granules, AIS feeds, or CMEMS grids fails."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            message=message,
            code="DATA_INGESTION_ERROR",
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            details=details,
        )


class ValidationError(PSentiException, CoreValidationError):
    """Raised when data contracts or parameters fail validation."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details,
        )


class ResourceNotFoundError(PSentiException):
    """Raised when a requested resource (dataset, task, record) cannot be found."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            message=message,
            code="RESOURCE_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
            details=details,
        )


class StorageConflictError(PSentiException):
    """Raised when an investigation already exists and overwrite is not permitted."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            message=message,
            code="STORAGE_CONFLICT",
            status_code=status.HTTP_409_CONFLICT,
            details=details,
        )


class PipelineExecutionError(PSentiException):
    """Raised when an algorithmic processing pipeline stage fails during execution."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            message=message,
            code="PIPELINE_ERROR",
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            details=details,
        )


class StorageError(PSentiException):
    """Raised when persistent storage, atomic staging, or database operations fail."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            message=message,
            code="STORAGE_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


async def psenti_exception_handler(request: Request, exc: PSentiException) -> JSONResponse:
    """Exception handler translating PSentiException to standard JSON response."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
                "path": request.url.path,
            }
        },
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Fallback exception handler for unhandled exceptions."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected internal server error occurred.",
                "details": str(exc) if request.app.debug else {},
                "path": request.url.path,
            }
        },
    )
