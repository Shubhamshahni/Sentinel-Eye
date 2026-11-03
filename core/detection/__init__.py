"""Detection and Computer Vision Package for Sentinel Eye v1.0."""

from core.contracts.detection_contract import (
    DetectionEvaluationReport,
    OilSpillDetectionResult,
    OilSpillPolygon,
    OilSpillSeverityEnum,
    SARSceneDetections,
    VesselDetection,
    VesselDetectionResult,
)
from core.detection.evaluator import DetectionEvaluator
from core.detection.oil_spill import (
    OilSpillSegmenter,
    extract_polygon_vertices,
)
from core.detection.pipeline import (
    SARDetectorPipeline,
    SARFeatureDetector,
)
from core.detection.vessel import (
    VesselDetector,
)
from core.detection.visualizer import DetectionOverlayGenerator

__all__ = [
    # Algorithms & Orchestrators
    "SARDetectorPipeline",
    "SARFeatureDetector",
    "OilSpillSegmenter",
    "VesselDetector",
    "DetectionOverlayGenerator",
    "DetectionEvaluator",
    "extract_polygon_vertices",
    # Data Contracts
    "SARSceneDetections",
    "DetectionEvaluationReport",
    "OilSpillPolygon",
    "OilSpillSeverityEnum",
    "OilSpillDetectionResult",
    "VesselDetection",
    "VesselDetectionResult",
]
