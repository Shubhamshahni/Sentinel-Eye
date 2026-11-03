"""Common schemas for API responses, provenance, and standard errors."""

from typing import Any, Dict, Optional
from pydantic import BaseModel, Field

STANDARD_SYNTHETIC_DISCLAIMER = (
    "ACADEMIC PROTOTYPE NOTICE: All detections, trajectories, and candidate vessel rankings "
    "are generated using synthetic simulation data. Candidate rankings reflect hydrodynamic "
    "and kinematic consistency, not legal proof of vessel attribution or regulatory discharge violation."
)


class ProvenanceResponse(BaseModel):
    """Metadata certifying synthetic origin and attribution disclaimer."""

    is_synthetic: bool = Field(default=True, description="Flag indicating synthetic demonstration provenance")
    provenance: str = Field(default="SYNTHETIC_SIMULATION", description="Data provenance classification string")
    disclaimer: str = Field(
        default=STANDARD_SYNTHETIC_DISCLAIMER,
        description="Legal attribution disclaimer and presumption of innocence notice",
    )


class ErrorDetail(BaseModel):
    """Structured error payload details."""

    code: str = Field(..., description="Machine-readable error code")
    message: str = Field(..., description="Human-readable description of error")
    details: Dict[str, Any] = Field(default_factory=dict, description="Contextual error diagnostics")
    path: Optional[str] = Field(default=None, description="Request path that triggered error")


class StandardErrorResponse(BaseModel):
    """Uniform error response wrapper."""

    error: ErrorDetail = Field(..., description="Detailed error information")
