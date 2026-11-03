"""Maritime AIS Telemetry Ingestion Module (Track B Foundation).

Independent module responsible for AIS message parsing (CSV and JSON), corrupt row
handling, coordinate and marine velocity validation, track aggregation, and external
streaming client interface definitions.
"""

from core.ais.client import AISStreamClient, BaseAISClient
from core.ais.correlator import AISCorrelator, compute_heading_ambiguity_delta
from core.ais.engine import AISCorrelationEngine
from core.ais.interpolator import (
    AISTrackInterpolator,
    angular_shortest_difference,
    interpolate_angle,
)
from core.ais.mismatch import TemporalMismatchDetector
from core.ais.parser import LocalAISParser
from core.ais.scorer import VesselSuspicionScorer
from core.ais.synthetic import SyntheticAISFixtureGenerator
from core.ais.validator import AISValidator

__all__ = [
    "AISValidator",
    "LocalAISParser",
    "BaseAISClient",
    "AISStreamClient",
    "TemporalMismatchDetector",
    "AISTrackInterpolator",
    "angular_shortest_difference",
    "interpolate_angle",
    "SyntheticAISFixtureGenerator",
    "AISCorrelator",
    "compute_heading_ambiguity_delta",
    "VesselSuspicionScorer",
    "AISCorrelationEngine",
]
