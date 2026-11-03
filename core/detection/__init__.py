"""Detection and Computer Vision Package for Sentinel Eye v1.0."""

from core.contracts.detection_contract import (
    OilSpillDetectionResult,
    OilSpillPolygon,
    OilSpillSeverityEnum,
    VesselDetection,
    VesselDetectionResult,
)
from core.detection.oil_spill import (
    OilSpillSegmenter,
    extract_polygon_vertices,
)
from core.detection.vessel import (
    VesselDetector,
)

__all__ = [
    "OilSpillSegmenter",
    "extract_polygon_vertices",
    "OilSpillPolygon",
    "OilSpillSeverityEnum",
    "OilSpillDetectionResult",
    "VesselDetector",
    "VesselDetection",
    "VesselDetectionResult",
]
