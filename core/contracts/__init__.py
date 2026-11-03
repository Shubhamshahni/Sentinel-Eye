"""P-Senti Common Data Contracts & Protocols.

Central schemas for SAR, AIS, CMEMS, and detection domain data models.
Strictly decoupled: individual domain engines communicate solely through these contracts.
"""

from core.contracts.ais_contract import AISRecord, AISTrack
from core.contracts.cmems_contract import DriftRequest, OceanCurrentGrid
from core.contracts.detection_contract import (
    DarkVesselCandidate,
    OilSpillPolygon,
    VesselDetection,
)
from core.contracts.sar_contract import (
    SARProductType,
    SARSceneMetadata,
    SARTile,
)
from core.contracts.types import (
    BoundingBox,
    GeoPoint,
    PolarizationEnum,
    TimestampRange,
)

__all__ = [
    # Primitive types
    "GeoPoint",
    "BoundingBox",
    "TimestampRange",
    "PolarizationEnum",
    # SAR contracts
    "SARProductType",
    "SARSceneMetadata",
    "SARTile",
    # AIS contracts
    "AISRecord",
    "AISTrack",
    # CMEMS contracts
    "OceanCurrentGrid",
    "DriftRequest",
    # Detection contracts
    "VesselDetection",
    "OilSpillPolygon",
    "DarkVesselCandidate",
]
