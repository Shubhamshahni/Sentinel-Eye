"""AIS vessel telemetry data contracts and track models."""

from datetime import datetime
from enum import Enum
from typing import List, Optional, Tuple
from pydantic import BaseModel, Field, field_validator


class TemporalMismatchStatusEnum(str, Enum):
    """Categorical status describing temporal alignment between AIS dataset and SAR scene."""

    SYNCHRONIZED = "SYNCHRONIZED"              # High temporal overlap within target observation window
    OVERLAPPING = "OVERLAPPING"                # Adequate temporal overlap with SAR scene time
    PARTIAL_OVERLAP = "PARTIAL_OVERLAP"        # Limited overlap; some tracks may be unrepresented
    DISJOINT_TEMPORAL_WINDOW = "DISJOINT_TEMPORAL_WINDOW"  # Completely disjoint; attribution strictly prohibited


class InterpolationMethodEnum(str, Enum):
    """Method used to derive vessel position at the exact SAR acquisition time."""

    EXACT_TIMESTAMP = "EXACT_TIMESTAMP"                        # Direct observation at T_SAR (±5s)
    SPHERICAL_INTERPOLATION = "SPHERICAL_INTERPOLATION"        # Bounded between reports (t1 <= T_SAR <= t2)
    DEAD_RECKONING_EXTRAPOLATION = "DEAD_RECKONING_EXTRAPOLATION"  # Forward projected (duration <= 15 min)
    FAILED_STALE_TRACK = "FAILED_STALE_TRACK"                  # Gap exceeds limits; extrapolation refused


class AISRecord(BaseModel):
    """Standardized single Automatic Identification System (AIS) telemetry point."""

    mmsi: int = Field(..., description="Maritime Mobile Service Identity (9-digit integer)")
    timestamp: datetime = Field(..., description="UTC ISO-8601 observation timestamp")
    latitude: float = Field(..., ge=-90.0, le=90.0, description="WGS-84 Latitude in decimal degrees")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="WGS-84 Longitude in decimal degrees")
    sog: Optional[float] = Field(default=None, ge=0.0, le=102.2, description="Speed Over Ground in knots")
    cog: Optional[float] = Field(default=None, ge=0.0, le=360.0, description="Course Over Ground in degrees")
    heading: Optional[float] = Field(default=None, ge=0.0, le=511.0, description="True Heading (0-359 or 511 unavailable)")
    nav_status: Optional[str] = Field(default=None, description="Navigation status descriptor or code")
    vessel_type: Optional[str] = Field(default=None, description="Vessel classification type")
    vessel_name: Optional[str] = Field(default=None, description="Vessel broadcast name")
    callsign: Optional[str] = Field(default=None, description="Radio callsign")
    length_m: Optional[float] = Field(default=None, gt=0.0, description="Vessel length overall in meters if recorded")
    width_m: Optional[float] = Field(default=None, gt=0.0, description="Vessel beam/width in meters if recorded")
    is_synthetic: bool = Field(default=False, description="Flag explicitly distinguishing synthetic telemetry")

    @field_validator("mmsi")
    @classmethod
    def validate_mmsi_length(cls, v: int) -> int:
        if not (100000000 <= v <= 999999999):
            raise ValueError(f"MMSI must be a valid 9-digit maritime identifier, got {v}")
        return v


class AISTrack(BaseModel):
    """Chronologically sorted sequence of AIS telemetry points for a specific vessel."""

    mmsi: int = Field(..., description="Maritime Mobile Service Identity")
    vessel_name: Optional[str] = Field(default=None, description="Vessel name")
    records: List[AISRecord] = Field(default_factory=list, description="Chronological AIS position reports")

    def add_record(self, record: AISRecord) -> None:
        """Add an AIS record and preserve chronological order."""
        if record.mmsi != self.mmsi:
            raise ValueError(f"Record MMSI {record.mmsi} does not match track MMSI {self.mmsi}")
        self.records.append(record)
        self.sort_chronologically()

    def sort_chronologically(self) -> None:
        """Sort contained records in ascending order of timestamp."""
        self.records.sort(key=lambda r: r.timestamp)

    @property
    def start_time(self) -> Optional[datetime]:
        """First observation timestamp in the track."""
        return self.records[0].timestamp if self.records else None

    @property
    def end_time(self) -> Optional[datetime]:
        """Latest observation timestamp in the track."""
        return self.records[-1].timestamp if self.records else None

    @property
    def point_count(self) -> int:
        """Total number of telemetry points in this track."""
        return len(self.records)

    def duration_seconds(self) -> float:
        """Total temporal span of the track in seconds."""
        if len(self.records) < 2:
            return 0.0
        return (self.records[-1].timestamp - self.records[0].timestamp).total_seconds()


class TemporalMismatchReport(BaseModel):
    """Diagnostic report evaluating temporal alignment between an AIS dataset and a SAR scene."""

    status: TemporalMismatchStatusEnum = Field(
        ...,
        description="Temporal alignment classification (e.g. SYNCHRONIZED vs DISJOINT_TEMPORAL_WINDOW)",
    )
    sar_scene_id: str = Field(default="UNKNOWN", description="Target SAR scene identifier")
    sar_acquisition_time: datetime = Field(..., description="Exact SAR acquisition timestamp (UTC)")
    ais_time_range: Optional[Tuple[datetime, datetime]] = Field(
        default=None,
        description="Min and Max timestamps observed in the evaluated AIS dataset",
    )
    ais_record_count: int = Field(default=0, ge=0, description="Total number of evaluated AIS records")
    temporal_gap_days: Optional[float] = Field(
        default=None,
        description="Temporal distance in days between closest AIS broadcast and SAR acquisition",
    )
    attribution_permitted: bool = Field(
        default=False,
        description="Strict guardrail flag: False prevents spurious spatial matching across disjoint time horizons",
    )
    message: str = Field(..., description="Human-readable diagnostic summary and guardrail explanation")
    is_synthetic: bool = Field(default=False, description="Whether the evaluated dataset is synthetic")


class InterpolatedAISPosition(BaseModel):
    """Estimated vessel state at the exact second of SAR scene acquisition with dynamic uncertainty."""

    mmsi: int = Field(..., description="Maritime Mobile Service Identity")
    vessel_name: Optional[str] = Field(default=None, description="Vessel broadcast name")
    vessel_type: Optional[str] = Field(default=None, description="Vessel classification type")
    callsign: Optional[str] = Field(default=None, description="Radio callsign")
    length_m: Optional[float] = Field(default=None, gt=0.0, description="Vessel length overall in meters if recorded")
    width_m: Optional[float] = Field(default=None, gt=0.0, description="Vessel beam/width in meters if recorded")
    target_time: datetime = Field(..., description="Target interpolation timestamp (exact T_SAR)")
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Estimated WGS-84 latitude at target_time")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Estimated WGS-84 longitude at target_time")
    sog: Optional[float] = Field(default=None, ge=0.0, le=102.2, description="Speed Over Ground at target_time in knots")
    cog: Optional[float] = Field(default=None, ge=0.0, le=360.0, description="Course Over Ground at target_time in degrees")
    heading: Optional[float] = Field(default=None, ge=0.0, le=511.0, description="Estimated true heading at target_time")
    method: InterpolationMethodEnum = Field(..., description="Algorithm used to estimate position")
    time_offset_seconds: float = Field(
        default=0.0,
        description="Absolute delta in seconds between target_time and closest actual AIS report",
    )
    reporting_interval_seconds: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Bounding reporting interval (t2 - t1) in seconds for bounded interpolation",
    )
    extrapolation_duration_seconds: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Duration of forward dead-reckoning extrapolation in seconds (strictly <= 900s)",
    )
    estimated_uncertainty_radius_m: float = Field(
        default=15.0,
        ge=0.0,
        description="Dynamic circular error probable radius in meters reflecting interval and speed",
    )
    is_extrapolated: bool = Field(default=False, description="True if position was derived via forward projection")
    is_stale: bool = Field(default=False, description="True if reporting interval exceeded 3600 seconds")
    is_synthetic: bool = Field(default=False, description="Flag indicating synthetic demonstration provenance")

