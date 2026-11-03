"""Domain exceptions for P-Senti core modules."""

from typing import Any, Dict, Optional


class PSentiDomainError(Exception):
    """Base exception for all P-Senti domain and core library operations."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class DataIngestionError(PSentiDomainError):
    """Raised when data loading, reading, parsing, or external client retrieval fails."""
    pass


class ValidationError(PSentiDomainError):
    """Raised when domain contracts, metadata, or coordinates fail validation checks."""
    pass


class ClientNotConfiguredError(DataIngestionError):
    """Raised when an external client is invoked without required credentials."""
    pass


class ClientUnimplementedError(DataIngestionError):
    """Raised when an external client operation is an explicit stub awaiting integration."""
    pass


class TemporalMismatchError(PSentiDomainError):
    """Raised when an AIS dataset's temporal coverage is disjoint from the target SAR acquisition window."""
    pass

