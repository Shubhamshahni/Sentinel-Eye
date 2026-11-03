"""P-Senti Common Data Contracts & Protocols.

Central schemas for SAR, AIS, CMEMS, and detection domain data models.
Strictly decoupled: individual domain engines communicate solely through these contracts.
"""

from core.contracts.ais_contract import (
    AISRecord,
    AISTrack,
    InterpolatedAISPosition,
    InterpolationMethodEnum,
    TemporalMismatchReport,
    TemporalMismatchStatusEnum,
)
from core.contracts.cmems_contract import DriftRequest, OceanCurrentGrid
from core.contracts.drift_contract import (
    BackwardSimulationResult,
    DriftCompatibilityTierEnum,
    DriftSimulationConfig,
    DriftTrajectory,
    IntegrationMethodEnum,
    OceanDriftResult,
    OriginZoneSlice,
    ParticleState,
    ParticleStatusEnum,
    StokesDriftVector,
    TrajectoryStep,
    VesselDriftCompatibility,
    WindVector,
)
from core.contracts.correlation_contract import (
    AISCarriageRequirementStatusEnum,
    AISCorrelationMatch,
    AISCorrelationResult,
    CoverageEvidenceStatusEnum,
    DarkVesselReport,
    UnmatchedAISTarget,
    VesselClassificationEnum,
)
from core.contracts.detection_contract import (
    DarkVesselCandidate,
    DetectionEvaluationReport,
    OilSpillDetectionResult,
    OilSpillPolygon,
    OilSpillSeverityEnum,
    SARSceneDetections,
    VesselDetection,
    VesselDetectionResult,
)
from core.contracts.sar_contract import (
    OilSlickFeatureConfig,
    SARProductType,
    SARSceneMetadata,
    SARTile,
    SyntheticGroundTruth,
    SyntheticRawSARScene,
    SyntheticSceneConfig,
    VesselFeatureConfig,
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
    "VesselFeatureConfig",
    "OilSlickFeatureConfig",
    "SyntheticSceneConfig",
    "SyntheticGroundTruth",
    "SyntheticRawSARScene",
    # AIS contracts
    "AISRecord",
    "AISTrack",
    "TemporalMismatchStatusEnum",
    "TemporalMismatchReport",
    "InterpolationMethodEnum",
    "InterpolatedAISPosition",
    # CMEMS contracts
    "OceanCurrentGrid",
    "DriftRequest",
    # Drift contracts
    "IntegrationMethodEnum",
    "ParticleStatusEnum",
    "WindVector",
    "StokesDriftVector",
    "DriftSimulationConfig",
    "ParticleState",
    "TrajectoryStep",
    "DriftTrajectory",
    "OriginZoneSlice",
    "BackwardSimulationResult",
    "DriftCompatibilityTierEnum",
    "VesselDriftCompatibility",
    "OceanDriftResult",
    # Correlation contracts
    "VesselClassificationEnum",
    "AISCarriageRequirementStatusEnum",
    "CoverageEvidenceStatusEnum",
    "AISCorrelationMatch",
    "DarkVesselReport",
    "UnmatchedAISTarget",
    "AISCorrelationResult",
    # Detection contracts
    "VesselDetection",
    "VesselDetectionResult",
    "OilSpillPolygon",
    "OilSpillSeverityEnum",
    "OilSpillDetectionResult",
    "DarkVesselCandidate",
    "SARSceneDetections",
    "DetectionEvaluationReport",
]
