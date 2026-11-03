"""Detection and Computer Vision Package for Sentinel Eye v1.0."""

from core.contracts.detection_contract import (
    OilSpillDetectionResult,
    OilSpillPolygon,
    OilSpillSeverityEnum,
    VesselDetection,
)
from core.detection.oil_spill import (
    OilSpillSegmenter,
    extract_polygon_vertices,
)

__all__ = [
    "OilSpillSegmenter",
    "extract_polygon_vertices",
    "OilSpillPolygon",
    "OilSpillSeverityEnum",
    "OilSpillDetectionResult",
    "VesselDetection",
]
