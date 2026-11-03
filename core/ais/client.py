"""External AIS client interface and streaming abstractions."""

from abc import ABC, abstractmethod
from typing import List, Optional

from core.contracts.ais_contract import AISRecord
from core.contracts.types import BoundingBox
from core.errors import ClientNotConfiguredError, ClientUnimplementedError


class BaseAISClient(ABC):
    """Abstract interface defining the contract for real-time and API-based AIS providers."""

    @abstractmethod
    def connect(self) -> None:
        """Establish connection to the external AIS stream or API."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Terminate connection cleanly."""
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """Return True if connection is active."""
        pass

    @abstractmethod
    def fetch_latest_records(self, bbox: Optional[BoundingBox] = None) -> List[AISRecord]:
        """Fetch latest batch of vessel telemetry records, optionally filtered by bounding box."""
        pass


class AISStreamClient(BaseAISClient):
    """Client interface stub for live AIS telemetry feeds (AISHub, Spire Maritime, or local NMEA UDP).

    Provides explicit contract definitions while maintaining strict offline decoupling.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        host: Optional[str] = None,
        port: Optional[int] = None,
        protocol: str = "tcp",
    ) -> None:
        self.api_key = api_key
        self.host = host
        self.port = port
        self.protocol = protocol.lower()
        self._connected: bool = False

    def connect(self) -> None:
        """Simulate or attempt connection to AIS stream.

        Raises:
            ClientNotConfiguredError: If feed parameters or API keys are missing.
            ClientUnimplementedError: When live network streaming is invoked in offline mode.
        """
        if not self.api_key and not (self.host and self.port):
            raise ClientNotConfiguredError(
                "AIS streaming client is not configured. Provide an API key (e.g. Spire/AISHub) or host/port for NMEA feed."
            )

        raise ClientUnimplementedError(
            "Live streaming AIS ingestion is an external network client stub. "
            "For offline processing, utilize LocalAISParser with local CSV or JSON logs."
        )

    def disconnect(self) -> None:
        """Close connection."""
        self._connected = False

    def is_connected(self) -> bool:
        """Check live connection status."""
        return self._connected

    def fetch_latest_records(self, bbox: Optional[BoundingBox] = None) -> List[AISRecord]:
        """Fetch records from stream or return empty list in local/offline mode."""
        if not self._connected:
            return []
        raise ClientUnimplementedError("Streaming record retrieval is not implemented in offline stub.")
