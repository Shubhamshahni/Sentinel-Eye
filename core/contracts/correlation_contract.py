"""Spatial-kinematic SAR-to-AIS correlation and calibrated dark-vessel classification contracts."""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

from core.contracts.types import GeoPoint


class VesselClassificationEnum(str, Enum):
    """Calibrated 5-tier classification hierarchy for maritime radar and AIS targets."""

    COOPERATIVE_VESSEL = "COOPERATIVE_VESSEL"
    """Valid radar-AIS association meeting spatial gating and kinematic tolerances."""

    POTENTIAL_DARK_VESSEL = "POTENTIAL_DARK_VESSEL"
    """Radar target with no AIS association within search radius; unconfirmed receiver coverage."""

    SUSPECTED_DARK_VESSEL = "SUSPECTED_DARK_VESSEL"
    """Strong corroborating evidence: verified receiver coverage + confirmed statutory AIS carriage requirement."""

    UNVERIFIED_RADAR_TARGET = "UNVERIFIED_RADAR_TARGET"
    """Low-confidence radar detection (conf < 0.50) lacking AIS; flagged as possible sea clutter or small craft."""

    UNMATCHED_AIS_GHOST = "UNMATCHED_AIS_GHOST"
    """AIS transponder report present in scene footprint without corresponding radar detection."""


class AISCarriageRequirementStatusEnum(str, Enum):
    """Statutory AIS carriage requirement determination status.

    Reflects legal obligations under international conventions (e.g. SOLAS Chapter V,
    Regulation 19) or applicable coastal state regulations:
    - MANDATORY: Confirmed statutory carriage requirement (e.g. verified passenger ship,
      cargo vessel >= 300 GT on international voyages / >= 500 GT domestic, or regional mandate).
    - EXEMPT: Confirmed statutory exemption (e.g. recreational craft, non-commercial vessel
      under statutory tonnage thresholds without passenger service).
    - UNDETERMINED: Undetermined. Radar sensors measure physical scattering (RCS, length, beam)
      but cannot definitively ascertain gross tonnage, passenger status, or flag jurisdiction.
    """

    MANDATORY = "MANDATORY"
    EXEMPT = "EXEMPT"
    UNDETERMINED = "UNDETERMINED"


class CoverageEvidenceStatusEnum(str, Enum):
    """Categorical status describing independent AIS receiver coverage and dataset completeness."""

    VERIFIED_ADEQUATE = "VERIFIED_ADEQUATE"
    """Independent coverage data confirms reliable terrestrial/satellite receiver reception in grid cell."""

    COVERAGE_UNAVAILABLE = "COVERAGE_UNAVAILABLE"
    """Receiver coverage data not available in scene metadata; dark-vessel status cannot be confirmed."""

    KNOWN_DEAD_ZONE = "KNOWN_DEAD_ZONE"
    """Area is identified as a terrestrial VHF receiver shadow, terrain blockage, or satellite revisit gap."""


class AISCorrelationMatch(BaseModel):
    """Successful 1-to-1 association between a SAR vessel detection and an interpolated AIS position."""

    match_id: str = Field(..., description="Unique correlation match identifier")
    sar_detection_id: str = Field(..., description="Matched SAR detection identifier")
    mmsi: int = Field(..., description="Matched AIS vessel Maritime Mobile Service Identity")
    vessel_name: Optional[str] = Field(default=None, description="AIS broadcast vessel name")
    vessel_type: Optional[str] = Field(default=None, description="AIS vessel type classification")
    distance_m: float = Field(..., ge=0.0, description="Great-circle distance between SAR centroid and AIS position in meters")
    heading_delta_deg: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=180.0,
        description="Angular heading delta in degrees considering 180-deg radar ambiguity",
    )
    dimension_match_ratio: Optional[float] = Field(
        default=None,
        gt=0.0,
        description="Length ratio L_SAR / L_AIS",
    )
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Normalized correlation confidence score [0.0 - 1.0]",
    )
    is_kinematically_consistent: bool = Field(
        default=True,
        description="True if kinematic orientation aligns within angular tolerance",
    )
    classification: VesselClassificationEnum = Field(
        default=VesselClassificationEnum.COOPERATIVE_VESSEL,
        description="Vessel classification category",
    )
    explainability_flags: List[str] = Field(
        default_factory=list,
        description="Physical and geometric reasoning criteria justifying association",
    )
    sar_location: Optional[GeoPoint] = Field(
        default=None,
        description="SAR target geographic coordinates",
    )
    ais_location: Optional[GeoPoint] = Field(
        default=None,
        description="Interpolated AIS geographic coordinates",
    )
    sar_confidence: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Underlying SAR detection confidence probability",
    )
    is_synthetic: bool = Field(
        default=False,
        description="Flag indicating synthetic demonstration provenance",
    )

    @field_validator("mmsi")
    @classmethod
    def validate_mmsi(cls, v: int) -> int:
        if not (100000000 <= v <= 999999999):
            raise ValueError(f"MMSI must be a valid 9-digit integer, got {v}")
        return v


class DarkVesselReport(BaseModel):
    """Calibrated diagnostic evaluation for a SAR vessel detection lacking an AIS match.

    Adheres strictly to scientific safeguards:
    The absence of an AIS match does NOT independently prove deliberate transponder shutdown.
    A SUSPECTED_DARK_VESSEL designation requires verified receiver coverage and corroborating evidence.
    If coverage information is unavailable, status remains POTENTIAL_DARK_VESSEL with explicit qualification.
    """

    sar_detection_id: str = Field(..., description="Source SAR detection identifier")
    detection_location: GeoPoint = Field(..., description="Geographic coordinates of unassociated radar target")
    sar_confidence: float = Field(..., ge=0.0, le=1.0, description="SAR radar detection confidence")
    estimated_length_m: Optional[float] = Field(default=None, gt=0.0, description="SAR estimated target length in meters")
    estimated_width_m: Optional[float] = Field(default=None, gt=0.0, description="SAR estimated target width in meters")
    estimated_heading_deg: Optional[float] = Field(default=None, ge=0.0, lt=360.0, description="SAR estimated heading in degrees")
    rcs_contrast_db: Optional[float] = Field(default=None, description="Radar cross section contrast above ambient ocean clutter in dB")
    nearest_ais_mmsi: Optional[int] = Field(default=None, description="MMSI of nearest interpolated AIS transponder")
    distance_to_nearest_ais_m: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Distance to nearest AIS transponder in meters",
    )
    classification: VesselClassificationEnum = Field(..., description="Calibrated classification tier")
    carriage_requirement: AISCarriageRequirementStatusEnum = Field(
        default=AISCarriageRequirementStatusEnum.UNDETERMINED,
        description="Statutory AIS carriage requirement status (MANDATORY, EXEMPT, or UNDETERMINED)",
    )
    carriage_determination_notes: Optional[str] = Field(
        default=None,
        description="Diagnostic commentary explaining legal carriage status or basis of determination",
    )
    coverage_evidence: CoverageEvidenceStatusEnum = Field(..., description="Evidence status of receiver coverage in the region")
    dark_confirmation_status: str = Field(..., description="Explicit confirmation status statement explaining coverage dependencies")
    classification_reasons: List[str] = Field(
        default_factory=list,
        description="Detailed explanatory criteria justifying classification tier",
    )
    is_synthetic: bool = Field(
        default=False,
        description="Flag indicating synthetic demonstration provenance",
    )


class UnmatchedAISTarget(BaseModel):
    """AIS transponder broadcast localized within scene boundaries without a corresponding radar detection."""

    mmsi: int = Field(..., description="Maritime Mobile Service Identity of unassociated AIS transponder")
    vessel_name: Optional[str] = Field(default=None, description="Broadcast vessel name")
    interpolated_location: GeoPoint = Field(..., description="Interpolated geographic location at SAR acquisition time")
    vessel_type: Optional[str] = Field(default=None, description="AIS vessel type classification")
    sog: Optional[float] = Field(default=None, ge=0.0, le=102.2, description="Speed Over Ground in knots")
    cog: Optional[float] = Field(default=None, ge=0.0, le=360.0, description="Course Over Ground in degrees")
    length_m: Optional[float] = Field(default=None, gt=0.0, description="Static ship length in meters if recorded")
    classification: VesselClassificationEnum = Field(
        default=VesselClassificationEnum.UNMATCHED_AIS_GHOST,
        description="Assigned classification tier",
    )
    possible_causes: List[str] = Field(
        default_factory=list,
        description="Diagnostic physical and operational causes for radar absence",
    )
    is_synthetic: bool = Field(
        default=False,
        description="Flag indicating synthetic demonstration provenance",
    )

    @field_validator("mmsi")
    @classmethod
    def validate_mmsi(cls, v: int) -> int:
        if not (100000000 <= v <= 999999999):
            raise ValueError(f"MMSI must be a valid 9-digit integer, got {v}")
        return v


class AISCorrelationResult(BaseModel):
    """Aggregate result container for spatial-kinematic AIS correlation and dark-vessel identification."""

    scene_id: str = Field(..., description="Source SAR scene granule identifier")
    matches: List[AISCorrelationMatch] = Field(
        default_factory=list,
        description="Successful 1-to-1 SAR-to-AIS associations",
    )
    dark_vessels: List[DarkVesselReport] = Field(
        default_factory=list,
        description="Unassociated radar targets evaluated under evidence-based classification hierarchy",
    )
    unmatched_ais: List[UnmatchedAISTarget] = Field(
        default_factory=list,
        description="AIS transponders inside scene extent lacking radar detections",
    )
    total_sar_detections: int = Field(default=0, ge=0, description="Total SAR detections evaluated")
    total_ais_positions: int = Field(default=0, ge=0, description="Total interpolated AIS positions evaluated")
    cooperative_count: int = Field(default=0, ge=0, description="Count of confirmed cooperative vessels")
    potential_dark_count: int = Field(default=0, ge=0, description="Count of potential dark vessels (unconfirmed coverage)")
    suspected_dark_count: int = Field(default=0, ge=0, description="Count of suspected dark vessels (verified coverage + SOLAS size/RCS)")
    unverified_target_count: int = Field(default=0, ge=0, description="Count of low-confidence radar detections (conf < 0.50)")
    unmatched_ais_count: int = Field(default=0, ge=0, description="Count of unmatched AIS targets in scene extent")
    coverage_status: CoverageEvidenceStatusEnum = Field(
        default=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
        description="Evaluated receiver coverage status",
    )
    attribution_permitted: bool = Field(
        default=True,
        description="Strict guardrail flag: False prevents spatial matching across disjoint time windows",
    )
    execution_time_ms: float = Field(default=0.0, ge=0.0, description="Total correlation pipeline latency in milliseconds")
    is_synthetic: bool = Field(
        default=False,
        description="Flag indicating synthetic demonstration provenance",
    )
    disclaimer: str = Field(
        default=(
            "OPERATIONAL INTELLIGENCE DISCLAIMER: Absence of AIS telemetry does not independently prove "
            "deliberate transponder shutdown. Dark-vessel designations are calibrated against verified receiver "
            "coverage and statutory SOLAS carriage mandates."
        ),
        description="Standard maritime legal and scientific disclaimer",
    )

    def get_match_by_sar_id(self, sar_detection_id: str) -> Optional[AISCorrelationMatch]:
        """Lookup a match by SAR detection identifier."""
        for m in self.matches:
            if m.sar_detection_id == sar_detection_id:
                return m
        return None

    def get_match_by_mmsi(self, mmsi: int) -> Optional[AISCorrelationMatch]:
        """Lookup a match by AIS MMSI."""
        for m in self.matches:
            if m.mmsi == mmsi:
                return m
        return None

    def get_dark_vessel_by_sar_id(self, sar_detection_id: str) -> Optional[DarkVesselReport]:
        """Lookup an unassociated radar target report by SAR detection identifier."""
        for d in self.dark_vessels:
            if d.sar_detection_id == sar_detection_id:
                return d
        return None

    def summary(self) -> Dict[str, Any]:
        """Generate high-level correlation metrics dictionary."""
        return {
            "scene_id": self.scene_id,
            "total_sar_detections": self.total_sar_detections,
            "total_ais_positions": self.total_ais_positions,
            "cooperative_vessels": self.cooperative_count,
            "potential_dark_vessels": self.potential_dark_count,
            "suspected_dark_vessels": self.suspected_dark_count,
            "unverified_radar_targets": self.unverified_target_count,
            "unmatched_ais_ghosts": self.unmatched_ais_count,
            "coverage_status": self.coverage_status.value,
            "attribution_permitted": self.attribution_permitted,
            "execution_time_ms": round(self.execution_time_ms, 2),
            "is_synthetic": self.is_synthetic,
        }

    def to_geojson_feature_collection(self) -> Dict[str, Any]:
        """Export correlation results to RFC 7946 GeoJSON FeatureCollection."""
        features: List[Dict[str, Any]] = []

        # 1. Matches (Cooperative vessels)
        for m in self.matches:
            loc = m.sar_location or m.ais_location
            if loc:
                features.append({
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [loc.lon, loc.lat],
                    },
                    "properties": {
                        "feature_type": "correlation_match",
                        "match_id": m.match_id,
                        "sar_detection_id": m.sar_detection_id,
                        "mmsi": m.mmsi,
                        "vessel_name": m.vessel_name,
                        "vessel_type": m.vessel_type,
                        "classification": m.classification.value,
                        "distance_m": round(m.distance_m, 1),
                        "heading_delta_deg": m.heading_delta_deg,
                        "dimension_match_ratio": m.dimension_match_ratio,
                        "confidence_score": round(m.confidence_score, 3),
                        "is_kinematically_consistent": m.is_kinematically_consistent,
                        "explainability_flags": m.explainability_flags,
                        "is_synthetic": m.is_synthetic,
                    },
                })

        # 2. Dark vessels & unverified radar targets
        for d in self.dark_vessels:
            features.append({
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [d.detection_location.lon, d.detection_location.lat],
                },
                "properties": {
                    "feature_type": "dark_vessel_candidate",
                    "sar_detection_id": d.sar_detection_id,
                    "classification": d.classification.value,
                    "carriage_requirement": d.carriage_requirement.value,
                    "carriage_determination_notes": d.carriage_determination_notes,
                    "sar_confidence": round(d.sar_confidence, 3),
                    "estimated_length_m": d.estimated_length_m,
                    "estimated_width_m": d.estimated_width_m,
                    "estimated_heading_deg": d.estimated_heading_deg,
                    "rcs_contrast_db": d.rcs_contrast_db,
                    "nearest_ais_mmsi": d.nearest_ais_mmsi,
                    "distance_to_nearest_ais_m": d.distance_to_nearest_ais_m,
                    "coverage_evidence": d.coverage_evidence.value,
                    "dark_confirmation_status": d.dark_confirmation_status,
                    "classification_reasons": d.classification_reasons,
                    "is_synthetic": d.is_synthetic,
                },
            })

        # 3. Unmatched AIS ghosts
        for u in self.unmatched_ais:
            features.append({
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [u.interpolated_location.lon, u.interpolated_location.lat],
                },
                "properties": {
                    "feature_type": "unmatched_ais_target",
                    "mmsi": u.mmsi,
                    "vessel_name": u.vessel_name,
                    "vessel_type": u.vessel_type,
                    "classification": u.classification.value,
                    "sog": u.sog,
                    "cog": u.cog,
                    "length_m": u.length_m,
                    "possible_causes": u.possible_causes,
                    "is_synthetic": u.is_synthetic,
                },
            })

        return {
            "type": "FeatureCollection",
            "properties": {
                "scene_id": self.scene_id,
                "summary": self.summary(),
                "disclaimer": self.disclaimer,
            },
            "features": features,
        }
