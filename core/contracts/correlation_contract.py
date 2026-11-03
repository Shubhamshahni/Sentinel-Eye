"""Spatial-kinematic SAR-to-AIS correlation and calibrated dark-vessel classification contracts."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

from core.contracts.ais_contract import TemporalMismatchReport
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


class InvestigativePriorityEnum(str, Enum):
    """Calibrated operational priority tiers for candidate polluter investigation.

    CRITICAL SCIENTIFIC & ATTRIBUTION SAFEGUARDS:
    These tiers designate investigative and reconnaissance priority for surveillance operators;
    they do NOT represent legal guilt, criminal culpability, or mathematical probability of discharge.
    Attribution is strictly preliminary co-location; Phase 5 hydrodynamic drift modeling is required
    for physical source assessment.
    """

    HIGH_PRIORITY = "HIGH_PRIORITY"
    """Priority score >= 75: Urgent investigative candidate (e.g. tanker or dark vessel immediately adjacent to confirmed slick)."""

    ELEVATED_PRIORITY = "ELEVATED_PRIORITY"
    """Priority score 50 - 74: Significant investigative relevance (e.g. vessel within 3 km or aligned with slick axis)."""

    LOW_PRIORITY = "LOW_PRIORITY"
    """Priority score 25 - 49: Minor investigative relevance (e.g. distant vessel or adjacent to look-alike slick)."""

    UNASSOCIATED_TRAFFIC = "UNASSOCIATED_TRAFFIC"
    """Priority score < 25: Normal maritime traffic with negligible physical co-location to slick."""

    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    """Radar detection confidence < 0.55 or temporal gap; attribution aborted under presumption of innocence."""


class SuspicionScoreBreakdown(BaseModel):
    """Explainable, multi-factor priority score component breakdown for a candidate vessel.

    Reflects explainability criteria and presumption of innocence defenses.
    """

    proximity_score: float = Field(..., ge=0.0, le=40.0, description="Spatial proximity contribution to nearest slick [0.0 - 40.0]")
    alignment_score: float = Field(..., ge=0.0, le=25.0, description="Trajectory & heading alignment contribution [0.0 - 25.0]")
    transponder_status_score: float = Field(..., ge=0.0, le=25.0, description="AIS transponder reporting status contribution [0.0 - 25.0]")
    vessel_capability_score: float = Field(..., ge=0.0, le=10.0, description="Vessel cargo/bunker capability profile contribution [0.0 - 10.0]")
    total_score: float = Field(..., ge=0.0, le=100.0, description="Total multi-factor suspicion priority score [0.0 - 100.0]")
    priority_level: InvestigativePriorityEnum = Field(..., description="Categorical investigative priority tier")
    vessel_capability_classification: str = Field(..., description="Capability category: TANKER, CARGO, SMALL_CRAFT, or UNKNOWN")
    is_look_alike_dampened: bool = Field(default=False, description="True if nearest slick was flagged as a biogenic/calm look-alike")
    reasoning_factors: List[str] = Field(default_factory=list, description="Explicit human-readable evidence strings justifying score")


class CorrelatedVessel(BaseModel):
    """Unified maritime vessel candidate record integrating radar, AIS identity, and suspicion scoring."""

    vessel_id: str = Field(..., description="SAR detection instance identifier")
    mmsi: Optional[int] = Field(default=None, description="Matched AIS Maritime Mobile Service Identity if cooperative")
    vessel_name: Optional[str] = Field(default=None, description="Matched vessel name from AIS if available")
    vessel_type: Optional[str] = Field(default=None, description="Matched vessel type from AIS if available")
    location: GeoPoint = Field(..., description="Vessel centroid coordinates")
    classification: VesselClassificationEnum = Field(..., description="5-tier maritime target classification")
    nearest_spill_id: Optional[str] = Field(default=None, description="Identifier of closest detected oil spill polygon")
    distance_to_spill_km: Optional[float] = Field(default=None, ge=0.0, description="Great-circle distance to closest spill in km")
    priority: SuspicionScoreBreakdown = Field(..., description="Multi-factor suspicion scoring breakdown")
    is_synthetic: bool = Field(default=False, description="Flag indicating synthetic demonstration provenance")


class AISCorrelationResult(BaseModel):
    """Aggregate result container for spatial-kinematic AIS correlation, dark-vessel identification, and polluter ranking."""

    scene_id: str = Field(..., description="Source SAR scene granule identifier")
    sar_acquisition_time: Optional[datetime] = Field(
        default=None,
        description="UTC acquisition timestamp of evaluated SAR scene",
    )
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
    correlated_vessels: List[CorrelatedVessel] = Field(
        default_factory=list,
        description="Unified list of evaluated vessels with classifications and suspicion scores",
    )
    priority_ranked_vessels: List[CorrelatedVessel] = Field(
        default_factory=list,
        description="Candidate polluters sorted deterministically by investigative priority score descending",
    )
    total_sar_detections: int = Field(default=0, ge=0, description="Total SAR detections evaluated")
    total_sar_vessels: int = Field(default=0, ge=0, description="Total detected vessels in SAR scene")
    total_ais_positions: int = Field(default=0, ge=0, description="Total interpolated AIS positions evaluated")
    cooperative_count: int = Field(default=0, ge=0, description="Count of confirmed cooperative vessels")
    matched_cooperative_vessels: int = Field(default=0, ge=0, description="Count of confirmed cooperative vessels")
    potential_dark_count: int = Field(default=0, ge=0, description="Count of potential dark vessels (unconfirmed coverage)")
    potential_dark_vessels: int = Field(default=0, ge=0, description="Count of potential dark vessels")
    suspected_dark_count: int = Field(default=0, ge=0, description="Count of suspected dark vessels (verified coverage + SOLAS size/RCS)")
    suspected_dark_vessels: int = Field(default=0, ge=0, description="Count of suspected dark vessels")
    unverified_target_count: int = Field(default=0, ge=0, description="Count of low-confidence radar detections (conf < 0.50)")
    unmatched_ais_count: int = Field(default=0, ge=0, description="Count of unmatched AIS targets in scene extent")
    unmatched_ais_targets: int = Field(default=0, ge=0, description="Count of unmatched AIS transponders in scene extent")
    coverage_status: CoverageEvidenceStatusEnum = Field(
        default=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
        description="Evaluated receiver coverage status",
    )
    attribution_permitted: bool = Field(
        default=True,
        description="Strict guardrail flag: False prevents spatial matching across disjoint time windows",
    )
    execution_time_ms: float = Field(default=0.0, ge=0.0, description="Total correlation pipeline latency in milliseconds")
    temporal_mismatch_report: Optional[TemporalMismatchReport] = Field(
        default=None,
        description="Telemetry overlap report; populated when temporal mismatch is evaluated",
    )
    is_synthetic: bool = Field(
        default=False,
        description="Flag indicating synthetic demonstration provenance",
    )
    is_simulated_correlation: bool = Field(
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
    investigative_disclaimer: str = Field(
        default=(
            "PRELIMINARY INVESTIGATIVE PRIORITY: Scores represent multi-factor spatial-kinematic co-location priority only. "
            "They do NOT represent probability of guilt or legal proof of discharge. Phase 5 Lagrangian hydrodynamic "
            "drift modeling and chemical fingerprinting are strictly required for forensic source assessment."
        ),
        description="Mandatory scientific and attribution safeguard notice",
    )

    def model_post_init(self, __context: Any) -> None:
        """Synchronize counts and provenance aliases between Plan 04-02 and Plan 04-03 naming conventions."""
        super().model_post_init(__context)

        # Total SAR targets
        if self.total_sar_vessels and not self.total_sar_detections:
            self.total_sar_detections = self.total_sar_vessels
        elif self.total_sar_detections and not self.total_sar_vessels:
            self.total_sar_vessels = self.total_sar_detections

        # Cooperative vessels
        if self.matched_cooperative_vessels and not self.cooperative_count:
            self.cooperative_count = self.matched_cooperative_vessels
        elif self.cooperative_count and not self.matched_cooperative_vessels:
            self.matched_cooperative_vessels = self.cooperative_count

        # Potential dark vessels
        if self.potential_dark_vessels and not self.potential_dark_count:
            self.potential_dark_count = self.potential_dark_vessels
        elif self.potential_dark_count and not self.potential_dark_vessels:
            self.potential_dark_vessels = self.potential_dark_count

        # Suspected dark vessels
        if self.suspected_dark_vessels and not self.suspected_dark_count:
            self.suspected_dark_count = self.suspected_dark_vessels
        elif self.suspected_dark_count and not self.suspected_dark_vessels:
            self.suspected_dark_vessels = self.suspected_dark_count

        # Unmatched AIS targets
        if self.unmatched_ais_targets and not self.unmatched_ais_count:
            self.unmatched_ais_count = self.unmatched_ais_targets
        elif self.unmatched_ais_count and not self.unmatched_ais_targets:
            self.unmatched_ais_targets = self.unmatched_ais_count

        # Synthetic provenance
        if self.is_synthetic and not self.is_simulated_correlation:
            self.is_simulated_correlation = self.is_synthetic
        elif self.is_simulated_correlation and not self.is_synthetic:
            self.is_synthetic = self.is_simulated_correlation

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

    def get_candidate_by_vessel_id(self, vessel_id: str) -> Optional[CorrelatedVessel]:
        """Lookup a scored candidate vessel by SAR detection ID."""
        for v in self.correlated_vessels:
            if v.vessel_id == vessel_id:
                return v
        return None

    def summary(self) -> Dict[str, Any]:
        """Generate high-level correlation and priority metrics dictionary."""
        high_pri = sum(1 for v in self.correlated_vessels if v.priority.priority_level == InvestigativePriorityEnum.HIGH_PRIORITY)
        elev_pri = sum(1 for v in self.correlated_vessels if v.priority.priority_level == InvestigativePriorityEnum.ELEVATED_PRIORITY)
        low_pri = sum(1 for v in self.correlated_vessels if v.priority.priority_level == InvestigativePriorityEnum.LOW_PRIORITY)
        unassoc = sum(1 for v in self.correlated_vessels if v.priority.priority_level == InvestigativePriorityEnum.UNASSOCIATED_TRAFFIC)
        insuff = sum(1 for v in self.correlated_vessels if v.priority.priority_level == InvestigativePriorityEnum.INSUFFICIENT_EVIDENCE)

        return {
            "scene_id": self.scene_id,
            "sar_acquisition_time": self.sar_acquisition_time.isoformat() if self.sar_acquisition_time else None,
            "total_sar_detections": self.total_sar_detections,
            "total_sar_vessels": self.total_sar_vessels,
            "total_ais_positions": self.total_ais_positions,
            "cooperative_vessels": self.cooperative_count,
            "potential_dark_vessels": self.potential_dark_count,
            "suspected_dark_vessels": self.suspected_dark_count,
            "unverified_radar_targets": self.unverified_target_count,
            "unmatched_ais_ghosts": self.unmatched_ais_count,
            "priority_summary": {
                "high_priority": high_pri,
                "elevated_priority": elev_pri,
                "low_priority": low_pri,
                "unassociated_traffic": unassoc,
                "insufficient_evidence": insuff,
            },
            "coverage_status": self.coverage_status.value,
            "attribution_permitted": self.attribution_permitted,
            "execution_time_ms": round(self.execution_time_ms, 2),
            "is_synthetic": self.is_synthetic,
        }

    def to_correlated_vessels_geojson(self) -> Dict[str, Any]:
        """Export candidate correlated vessels and priority breakdowns to RFC 7946 GeoJSON FeatureCollection."""
        features: List[Dict[str, Any]] = []

        for v in self.priority_ranked_vessels or self.correlated_vessels:
            features.append({
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [v.location.lon, v.location.lat],
                },
                "properties": {
                    "feature_type": "correlated_vessel",
                    "vessel_id": v.vessel_id,
                    "mmsi": v.mmsi,
                    "vessel_name": v.vessel_name,
                    "vessel_type": v.vessel_type,
                    "classification": v.classification.value,
                    "nearest_spill_id": v.nearest_spill_id,
                    "distance_to_spill_km": round(v.distance_to_spill_km, 2) if v.distance_to_spill_km is not None else None,
                    "priority_score": round(v.priority.total_score, 2),
                    "priority_level": v.priority.priority_level.value,
                    "proximity_score": round(v.priority.proximity_score, 2),
                    "alignment_score": round(v.priority.alignment_score, 2),
                    "transponder_status_score": round(v.priority.transponder_status_score, 2),
                    "vessel_capability_score": round(v.priority.vessel_capability_score, 2),
                    "vessel_capability_classification": v.priority.vessel_capability_classification,
                    "is_look_alike_dampened": v.priority.is_look_alike_dampened,
                    "reasoning_factors": v.priority.reasoning_factors,
                    "is_synthetic": v.is_synthetic,
                },
            })

        return {
            "type": "FeatureCollection",
            "properties": {
                "scene_id": self.scene_id,
                "sar_acquisition_time": self.sar_acquisition_time.isoformat() if self.sar_acquisition_time else None,
                "total_vessels": len(features),
                "summary": self.summary(),
                "investigative_disclaimer": self.investigative_disclaimer,
            },
            "features": features,
        }

    def to_dark_vessels_geojson(self) -> Dict[str, Any]:
        """Export standalone GeoJSON FeatureCollection containing only potential/suspected dark vessels and unverified targets."""
        features: List[Dict[str, Any]] = []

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

        return {
            "type": "FeatureCollection",
            "properties": {
                "scene_id": self.scene_id,
                "sar_acquisition_time": self.sar_acquisition_time.isoformat() if self.sar_acquisition_time else None,
                "total_dark_candidates": len(features),
                "coverage_status": self.coverage_status.value,
                "disclaimer": self.disclaimer,
            },
            "features": features,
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
