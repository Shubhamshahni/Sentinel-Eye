"""AIS vessel telemetry data contracts and track models."""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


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
