"""Maritime AIS Telemetry Ingestion Module (Track B Foundation).

Independent module responsible for AIS message parsing (CSV and JSON), corrupt row
handling, coordinate and marine velocity validation, track aggregation, and external
streaming client interface definitions.
"""

from core.ais.client import AISStreamClient, BaseAISClient
from core.ais.parser import LocalAISParser
from core.ais.validator import AISValidator

__all__ = [
    "AISValidator",
    "LocalAISParser",
    "BaseAISClient",
    "AISStreamClient",
]
