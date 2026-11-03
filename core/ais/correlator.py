"""Spatial-Kinematic AIS Correlation and Evidence-Calibrated Dark Vessel Identification Engine.

Adheres strictly to scientific safeguards:
1. Never accesses SAR ground truth during inference.
2. Never manufactures matches using detector outputs.
3. Never claims absence of AIS proves deliberate transponder shutdown.
4. Accounts for dynamic positional and interpolation uncertainty.
5. Strictly enforces optimal 1-to-1 bipartite assignment using the Kuhn-Munkres (Hungarian)
   algorithm (scipy.optimize.linear_sum_assignment) to prevent assigning one AIS track to multiple radar targets.
6. Resolves 180° radar heading ambiguity against AIS COG/heading.
7. Evaluates dimension compatibility where static vessel telemetry is available.
8. Enforces coverage-dependent classification rules: dark-vessel status cannot be confirmed without verified
   receiver coverage evidence; otherwise retains unconfirmed status with explicit diagnostic disclosure.
9. Classifies low-confidence radar detections (conf < 0.50) as UNVERIFIED_RADAR_TARGET to prevent false accusations against sea clutter.
10. Separates operational suspicion from statutory AIS carriage determinations: radar dimensions and RCS
    reflect physical scattering properties, NOT legal carriage requirements under SOLAS Reg V/19.
11. Preserves temporal mismatch protection by rejecting attribution across disjoint time horizons.
"""

from datetime import datetime, timezone
import math
import time
from typing import Dict, List, Optional, Sequence, Set, Tuple, Union

import numpy as np

try:
    from scipy.optimize import linear_sum_assignment
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "SciPy is required for optimal Kuhn-Munkres bipartite association "
        "(scipy.optimize.linear_sum_assignment). Please install scipy."
    ) from exc

from core.contracts.ais_contract import InterpolatedAISPosition, TemporalMismatchReport
from core.contracts.correlation_contract import (
    AISCarriageRequirementStatusEnum,
    AISCorrelationMatch,
    AISCorrelationResult,
    CoverageEvidenceStatusEnum,
    DarkVesselReport,
    UnmatchedAISTarget,
    VesselClassificationEnum,
)
from core.contracts.detection_contract import VesselDetection
from core.contracts.types import BoundingBox, GeoPoint
from core.errors import TemporalMismatchError
from core.utils.geo import bbox_contains, haversine_distance


def compute_heading_ambiguity_delta(
    sar_heading_deg: float,
    ais_heading_deg: float,
) -> Tuple[float, bool]:
    """Compute shortest angular delta taking into account 180° radar heading ambiguity.

    Radar sensors estimate vessel orientation from the target cluster's principal axis,
    which does not inherently distinguish bow from stern (180° ambiguity).

    Args:
        sar_heading_deg: Estimated SAR vessel orientation in degrees [0, 360).
        ais_heading_deg: True heading or Course Over Ground from AIS in degrees [0, 360).

    Returns:
        Tuple of:
            delta_deg: Minimum angular difference in degrees [0, 90].
            flipped_180: True if minimum delta was achieved by flipping SAR heading 180°.
    """
    # 1. Direct angular difference along shortest circle path [-180, 180)
    diff_direct = abs((sar_heading_deg - ais_heading_deg + 180.0) % 360.0 - 180.0)

    # 2. Opposite (180°-flipped) angular difference
    sar_opp = (sar_heading_deg + 180.0) % 360.0
    diff_opp = abs((sar_opp - ais_heading_deg + 180.0) % 360.0 - 180.0)

    if diff_opp < diff_direct:
        return diff_opp, True
    return diff_direct, False


class AISCorrelator:
    """Spatial-kinematic SAR-AIS correlator with calibrated 5-tier classification hierarchy."""

    COST_UNMATCHABLE = 1e9

    def __init__(
        self,
        max_association_distance_m: float = 1200.0,
        heading_tolerance_deg: float = 45.0,
        length_tolerance_ratio: float = 0.50,
        low_confidence_sar_threshold: float = 0.50,
        enforce_temporal_mismatch_gate: bool = True,
    ) -> None:
        """Initialize AIS correlation engine with physical tolerances.

        Args:
            max_association_distance_m: Base spatial gating radius in meters (default 1200m).
            heading_tolerance_deg: Maximum permissible angular divergence in degrees (default 45°).
            length_tolerance_ratio: Maximum relative dimension discrepancy |L_sar - L_ais| / L_ais (default 0.50).
            low_confidence_sar_threshold: Detection probability cutoff below which targets are deemed unverified (default 0.50).
            enforce_temporal_mismatch_gate: If True, raises TemporalMismatchError if input dataset has disjoint time window.
        """
        self.max_association_distance_m = max_association_distance_m
        self.heading_tolerance_deg = heading_tolerance_deg
        self.length_tolerance_ratio = length_tolerance_ratio
        self.low_confidence_sar_threshold = low_confidence_sar_threshold
        self.enforce_temporal_mismatch_gate = enforce_temporal_mismatch_gate

    def correlate(
        self,
        sar_detections: Sequence[VesselDetection],
        interpolated_ais: Sequence[InterpolatedAISPosition],
        scene_bbox: Optional[BoundingBox] = None,
        scene_id: str = "UNKNOWN_SCENE",
        coverage_status: CoverageEvidenceStatusEnum = CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
        mismatch_report: Optional[TemporalMismatchReport] = None,
        vessel_carriage_requirements: Optional[
            Dict[str, Union[AISCarriageRequirementStatusEnum, str]]
        ] = None,
    ) -> AISCorrelationResult:
        """Correlate SAR vessel detections against interpolated AIS tracks.

        Bipartite association is solved using the Kuhn-Munkres (Hungarian) algorithm via
        `scipy.optimize.linear_sum_assignment` on the thresholded distance cost matrix,
        guaranteeing a mathematically optimal 1-to-1 matching that globally minimizes
        total assignment distance.

        Args:
            sar_detections: Algorithmic radar vessel detections from Phase 3.
            interpolated_ais: Interpolated AIS telemetry positions at exact SAR acquisition time.
            scene_bbox: Geographic bounding box of SAR scene (used to bound AIS ghost identification).
            scene_id: Descriptive granule identifier for tracking and reporting.
            coverage_status: Independent AIS receiver coverage status in the region.
            mismatch_report: Optional temporal alignment report from TemporalMismatchDetector.
            vessel_carriage_requirements: Optional dictionary mapping sar_detection_id to verified
                AISCarriageRequirementStatusEnum (MANDATORY, EXEMPT, or UNDETERMINED).

        Returns:
            AISCorrelationResult containing 1-to-1 matches, evidence-calibrated dark vessel reports,
            unmatched AIS ghosts, and explainability records.
        """
        start_time = time.perf_counter()

        # Guardrail 1: Enforce Temporal Mismatch Gate
        if mismatch_report is not None and not mismatch_report.attribution_permitted:
            if self.enforce_temporal_mismatch_gate:
                raise TemporalMismatchError(
                    f"AIS correlation refused: {mismatch_report.message}",
                    details={
                        "scene_id": scene_id,
                        "status": mismatch_report.status.value,
                        "temporal_gap_days": mismatch_report.temporal_gap_days,
                    },
                )
            else:
                elapsed_ms = (time.perf_counter() - start_time) * 1000.0
                return AISCorrelationResult(
                    scene_id=scene_id,
                    matches=[],
                    dark_vessels=[],
                    unmatched_ais=[],
                    total_sar_detections=len(sar_detections),
                    total_ais_positions=len(interpolated_ais),
                    attribution_permitted=False,
                    execution_time_ms=elapsed_ms,
                    coverage_status=coverage_status,
                    disclaimer=(
                        "ATTRIBUTION ABORTED: Temporal mismatch gate strictly blocked correlation "
                        "due to disjoint time horizon between AIS telemetry and SAR scene."
                    ),
                )

        # Track synthetic provenance
        is_synthetic = any(v.is_simulated_ground_truth for v in sar_detections) or any(
            a.is_synthetic for a in interpolated_ais
        )

        num_sar = len(sar_detections)
        num_ais = len(interpolated_ais)

        # Handle empty inputs gracefully
        if num_sar == 0 and num_ais == 0:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return AISCorrelationResult(
                scene_id=scene_id,
                matches=[],
                dark_vessels=[],
                unmatched_ais=[],
                total_sar_detections=0,
                total_ais_positions=0,
                coverage_status=coverage_status,
                execution_time_ms=elapsed_ms,
                is_synthetic=is_synthetic,
            )

        # Step 1: Distance Matrix Computation with Dynamic Gating
        dist_matrix = np.zeros((num_sar, num_ais), dtype=np.float64)
        dynamic_gates = np.zeros(num_ais, dtype=np.float64)
        ais_geopoints = [GeoPoint(lat=a.latitude, lon=a.longitude) for a in interpolated_ais]

        for j, ais_pos in enumerate(interpolated_ais):
            # Dynamic uncertainty expansion
            dynamic_gates[j] = self.max_association_distance_m + ais_pos.estimated_uncertainty_radius_m

        for i, sar_det in enumerate(sar_detections):
            for j in range(num_ais):
                dist_matrix[i, j] = haversine_distance(
                    sar_det.location,
                    ais_geopoints[j],
                    unit="m",
                )

        # Step 2: Optimal Bipartite Association (1-to-1 matching via Hungarian algorithm)
        matched_pairs: List[Tuple[int, int]] = []
        if num_sar > 0 and num_ais > 0:
            cost_matrix = np.full((num_sar, num_ais), self.COST_UNMATCHABLE, dtype=np.float64)
            for i in range(num_sar):
                for j in range(num_ais):
                    if dist_matrix[i, j] <= dynamic_gates[j]:
                        cost_matrix[i, j] = dist_matrix[i, j]

            # Optimal Kuhn-Munkres linear sum assignment
            row_ind, col_ind = linear_sum_assignment(cost_matrix)
            for r, c in zip(row_ind, col_ind):
                if cost_matrix[r, c] < (self.COST_UNMATCHABLE / 2.0):
                    matched_pairs.append((int(r), int(c)))

        matched_sar_indices: Set[int] = {r for r, _ in matched_pairs}
        matched_ais_indices: Set[int] = {c for _, c in matched_pairs}

        # Step 3: Kinematic Cross-Validation and Match Construction
        matches: List[AISCorrelationMatch] = []
        for r_idx, c_idx in matched_pairs:
            sar_vessel = sar_detections[r_idx]
            ais_track = interpolated_ais[c_idx]
            dist_m = float(dist_matrix[r_idx, c_idx])
            gate_m = float(dynamic_gates[c_idx])

            match = self._build_correlation_match(
                sar_vessel=sar_vessel,
                ais_pos=ais_track,
                distance_m=dist_m,
                gate_m=gate_m,
                match_index=len(matches) + 1,
            )
            matches.append(match)

        # Step 4: Evidence-Calibrated Dark Vessel Classification (Unassociated Radar Targets)
        dark_vessels: List[DarkVesselReport] = []
        for i, sar_det in enumerate(sar_detections):
            if i in matched_sar_indices:
                continue

            # Identify nearest AIS transponder distance and MMSI if available
            nearest_mmsi: Optional[int] = None
            nearest_dist: Optional[float] = None
            if num_ais > 0:
                nearest_j = int(np.argmin(dist_matrix[i, :]))
                nearest_mmsi = interpolated_ais[nearest_j].mmsi
                nearest_dist = round(float(dist_matrix[i, nearest_j]), 1)

            # Determine statutory AIS carriage requirement status
            carriage_req = AISCarriageRequirementStatusEnum.UNDETERMINED
            if vessel_carriage_requirements and sar_det.detection_id in vessel_carriage_requirements:
                val = vessel_carriage_requirements[sar_det.detection_id]
                carriage_req = (
                    val
                    if isinstance(val, AISCarriageRequirementStatusEnum)
                    else AISCarriageRequirementStatusEnum(str(val))
                )

            report = self._classify_unassociated_radar_target(
                sar_det=sar_det,
                nearest_mmsi=nearest_mmsi,
                nearest_distance_m=nearest_dist,
                coverage_status=coverage_status,
                carriage_requirement=carriage_req,
            )
            dark_vessels.append(report)

        # Step 5: Unmatched AIS Target Identification (Ghosts / Sub-threshold / Spoofing)
        unmatched_ais: List[UnmatchedAISTarget] = []
        for j, ais_pos in enumerate(interpolated_ais):
            if j in matched_ais_indices:
                continue

            # Verify if inside scene bounding box
            pt = ais_geopoints[j]
            if scene_bbox is not None and not bbox_contains(scene_bbox, pt):
                # Target is outside SAR imaging swath; legitimate exclusion rather than ghost
                continue

            ghost_target = self._build_unmatched_ais_target(ais_pos, location=pt)
            unmatched_ais.append(ghost_target)

        # Step 6: Summary Metrics and Assembly
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        cooperative_count = sum(
            1 for m in matches if m.classification == VesselClassificationEnum.COOPERATIVE_VESSEL
        )
        potential_dark_count = sum(
            1 for d in dark_vessels if d.classification == VesselClassificationEnum.POTENTIAL_DARK_VESSEL
        )
        suspected_dark_count = sum(
            1 for d in dark_vessels if d.classification == VesselClassificationEnum.SUSPECTED_DARK_VESSEL
        )
        unverified_count = sum(
            1 for d in dark_vessels if d.classification == VesselClassificationEnum.UNVERIFIED_RADAR_TARGET
        )

        return AISCorrelationResult(
            scene_id=scene_id,
            matches=matches,
            dark_vessels=dark_vessels,
            unmatched_ais=unmatched_ais,
            total_sar_detections=num_sar,
            total_ais_positions=num_ais,
            cooperative_count=cooperative_count,
            potential_dark_count=potential_dark_count,
            suspected_dark_count=suspected_dark_count,
            unverified_target_count=unverified_count,
            unmatched_ais_count=len(unmatched_ais),
            coverage_status=coverage_status,
            attribution_permitted=True,
            execution_time_ms=elapsed_ms,
            is_synthetic=is_synthetic,
        )

    def _build_correlation_match(
        self,
        sar_vessel: VesselDetection,
        ais_pos: InterpolatedAISPosition,
        distance_m: float,
        gate_m: float,
        match_index: int,
    ) -> AISCorrelationMatch:
        """Construct verified cooperative match record with kinematic explainability flags."""
        explainability_flags: List[str] = [
            f"SPATIAL_GATE_MET: Distance {distance_m:.1f}m <= threshold {gate_m:.1f}m",
        ]

        # 1. Heading Alignment with 180° ambiguity handling
        heading_delta_deg: Optional[float] = None
        is_kinematically_consistent = True

        ais_heading_ref = ais_pos.heading if (ais_pos.heading is not None and ais_pos.heading <= 360.0) else ais_pos.cog
        if sar_vessel.estimated_heading_deg is not None and ais_heading_ref is not None:
            delta, flipped = compute_heading_ambiguity_delta(
                sar_heading_deg=sar_vessel.estimated_heading_deg,
                ais_heading_deg=ais_heading_ref,
            )
            heading_delta_deg = round(delta, 1)

            if delta <= self.heading_tolerance_deg:
                is_kinematically_consistent = True
                if flipped:
                    explainability_flags.append(
                        f"KINEMATIC_HEADING_AMBIGUITY_RESOLVED: SAR orientation aligned with AIS COG via 180° flip (delta={delta:.1f}° <= {self.heading_tolerance_deg}°)"
                    )
                else:
                    explainability_flags.append(
                        f"KINEMATIC_HEADING_ALIGNED: SAR orientation aligned with AIS COG (delta={delta:.1f}° <= {self.heading_tolerance_deg}°)"
                    )
            else:
                is_kinematically_consistent = False
                explainability_flags.append(
                    f"KINEMATIC_HEADING_DIVERGENT: Delta {delta:.1f}° exceeds tolerance {self.heading_tolerance_deg}°"
                )
        else:
            explainability_flags.append("KINEMATIC_HEADING_UNAVAILABLE: Heading telemetry absent on SAR or AIS target")

        # 2. Dimension Compatibility Comparison
        dimension_match_ratio: Optional[float] = None
        is_dimension_compatible: Optional[bool] = None

        if sar_vessel.estimated_length_m is not None and ais_pos.length_m is not None and ais_pos.length_m > 0:
            ratio = sar_vessel.estimated_length_m / ais_pos.length_m
            rel_diff = abs(sar_vessel.estimated_length_m - ais_pos.length_m) / ais_pos.length_m
            dimension_match_ratio = round(ratio, 2)

            if rel_diff <= self.length_tolerance_ratio:
                is_dimension_compatible = True
                explainability_flags.append(
                    f"DIMENSION_COMPATIBLE: SAR length {sar_vessel.estimated_length_m:.1f}m matches AIS static {ais_pos.length_m:.1f}m (ratio={dimension_match_ratio:.2f})"
                )
            else:
                is_dimension_compatible = False
                explainability_flags.append(
                    f"DIMENSION_DISCREPANT: SAR length {sar_vessel.estimated_length_m:.1f}m diverges from AIS static {ais_pos.length_m:.1f}m (ratio={dimension_match_ratio:.2f})"
                )
        else:
            explainability_flags.append("DIMENSIONS_UNAVAILABLE: Static vessel dimensions not recorded in telemetry")

        # 3. Dynamic Uncertainty & Extrapolation Note
        if ais_pos.is_extrapolated:
            explainability_flags.append(
                f"DEAD_RECKONING_EXTRAPOLATION: Projected over {ais_pos.extrapolation_duration_seconds}s (uncertainty radius={ais_pos.estimated_uncertainty_radius_m:.1f}m)"
            )
        elif ais_pos.reporting_interval_seconds:
            explainability_flags.append(
                f"BOUNDED_INTERPOLATION: Bounded across {ais_pos.reporting_interval_seconds:.0f}s interval"
            )

        # 4. Association Confidence Calculation
        dist_score = max(0.0, 1.0 - (distance_m / max(1.0, gate_m)))
        conf = 0.60 * dist_score + 0.40 * sar_vessel.confidence

        if heading_delta_deg is not None:
            conf += 0.15 if is_kinematically_consistent else -0.15
        if is_dimension_compatible is True:
            conf += 0.05
        elif is_dimension_compatible is False:
            conf -= 0.10

        conf = max(0.0, min(1.0, conf))

        return AISCorrelationMatch(
            match_id=f"MATCH_{match_index:03d}_{sar_vessel.detection_id}",
            sar_detection_id=sar_vessel.detection_id,
            mmsi=ais_pos.mmsi,
            vessel_name=ais_pos.vessel_name,
            vessel_type=ais_pos.vessel_type,
            distance_m=round(distance_m, 1),
            heading_delta_deg=heading_delta_deg,
            dimension_match_ratio=dimension_match_ratio,
            confidence_score=round(conf, 3),
            is_kinematically_consistent=is_kinematically_consistent,
            classification=VesselClassificationEnum.COOPERATIVE_VESSEL,
            explainability_flags=explainability_flags,
            sar_location=sar_vessel.location,
            ais_location=GeoPoint(lat=ais_pos.latitude, lon=ais_pos.longitude),
            sar_confidence=sar_vessel.confidence,
            is_synthetic=sar_vessel.is_simulated_ground_truth or ais_pos.is_synthetic,
        )

    def _classify_unassociated_radar_target(
        self,
        sar_det: VesselDetection,
        nearest_mmsi: Optional[int],
        nearest_distance_m: Optional[float],
        coverage_status: CoverageEvidenceStatusEnum,
        carriage_requirement: AISCarriageRequirementStatusEnum = AISCarriageRequirementStatusEnum.UNDETERMINED,
    ) -> DarkVesselReport:
        """Classify unassociated radar target according to calibrated evidence taxonomy.

        Adheres strictly to legal & scientific safeguards:
        - RCS contrast indicates physical radar scattering, NEVER statutory carriage requirement.
        - 20-metre length is NOT presented as a universal SOLAS requirement (SOLAS Reg V/19
          specifies gross tonnage thresholds: >=300 GT international, >=500 GT domestic, or passenger service).
        - If statutory carriage is UNDETERMINED (default from radar alone), the vessel is NOT
          automatically accused of being a suspected dark vessel; it remains POTENTIAL_DARK_VESSEL.
        - Elevation to SUSPECTED_DARK_VESSEL requires verified receiver coverage AND confirmed mandatory carriage.
        """
        reasons: List[str] = []

        # Tier 4: Low-confidence radar target
        if sar_det.confidence < self.low_confidence_sar_threshold:
            classification = VesselClassificationEnum.UNVERIFIED_RADAR_TARGET
            dark_status = (
                f"UNVERIFIED: Radar detection confidence ({sar_det.confidence:.2f} < {self.low_confidence_sar_threshold:.2f}) "
                f"below verification threshold; flagged as possible clutter or small craft rather than dark vessel"
            )
            carriage_notes = (
                "Carriage evaluation suspended: target detection confidence is insufficient to confirm a physical vessel."
            )
            reasons.append(
                f"Detection confidence {sar_det.confidence:.2f} is below the {self.low_confidence_sar_threshold:.2f} threshold"
            )
            reasons.append("Absence of AIS cannot substantiate non-cooperation accusation for unverified radar targets")
            if nearest_distance_m is not None:
                reasons.append(f"Nearest AIS transponder located {nearest_distance_m:.0f}m away")

        # High-confidence detection lacking AIS
        else:
            if coverage_status == CoverageEvidenceStatusEnum.VERIFIED_ADEQUATE:
                if carriage_requirement == AISCarriageRequirementStatusEnum.MANDATORY:
                    classification = VesselClassificationEnum.SUSPECTED_DARK_VESSEL
                    dark_status = (
                        "CONFIRMED_NON_REPORTING: Verified receiver coverage with confirmed mandatory AIS carriage requirement"
                    )
                    carriage_notes = (
                        "Confirmed mandatory carriage: vessel has established statutory obligation to broadcast AIS "
                        "(e.g. passenger vessel, >=300 GT international, or applicable statutory mandate)."
                    )
                    reasons.append("Independent AIS receiver coverage verified adequate in the surveillance sector")
                    reasons.append("Target has confirmed mandatory statutory AIS carriage requirement")
                    if sar_det.estimated_length_m is not None:
                        reasons.append(f"Estimated target length is {sar_det.estimated_length_m:.1f}m")
                    if sar_det.rcs_contrast_db is not None:
                        reasons.append(f"Target RCS contrast is {sar_det.rcs_contrast_db:.1f} dB (physical scattering)")
                    reasons.append(
                        f"No AIS transponder associated within search gate (nearest AIS at {nearest_distance_m or 'N/A'}m)"
                    )

                elif carriage_requirement == AISCarriageRequirementStatusEnum.EXEMPT:
                    classification = VesselClassificationEnum.POTENTIAL_DARK_VESSEL
                    dark_status = (
                        "EXEMPT_NON_REPORTING: Verified receiver coverage, but vessel has confirmed statutory exemption from AIS carriage"
                    )
                    carriage_notes = (
                        "Confirmed statutory exemption: vessel is legally exempt from AIS broadcast requirements; "
                        "absence of telemetry is non-infringing."
                    )
                    reasons.append("Independent AIS receiver coverage verified adequate in surveillance sector")
                    reasons.append(
                        "Target has confirmed statutory exemption from AIS carriage; absence of telemetry is legally permissible"
                    )
                    if nearest_distance_m is not None:
                        reasons.append(f"Nearest AIS transponder located {nearest_distance_m:.0f}m away")

                else:
                    # carriage_requirement == AISCarriageRequirementStatusEnum.UNDETERMINED
                    classification = VesselClassificationEnum.POTENTIAL_DARK_VESSEL
                    dark_status = (
                        "POTENTIAL_NON_REPORTING: Verified receiver coverage, but statutory AIS carriage requirement is undetermined"
                    )
                    carriage_notes = (
                        "Statutory AIS carriage requirement is undetermined: gross tonnage, passenger status, "
                        "and flag jurisdiction cannot be established from radar imagery alone (SOLAS Reg V/19 "
                        "specifies carriage by gross tonnage [>=300 GT international, >=500 GT domestic] or passenger service; "
                        "RCS contrast and radar dimensions reflect physical scattering, not legal broadcast obligations)."
                    )
                    reasons.append("Independent AIS receiver coverage verified adequate in surveillance sector")
                    reasons.append(
                        "Statutory AIS carriage requirement is UNDETERMINED: radar observations cannot verify gross tonnage, "
                        "passenger capacity, or flag jurisdiction"
                    )
                    reasons.append(
                        "RCS contrast and radar dimensions reflect physical scattering, not statutory broadcast obligations"
                    )
                    reasons.append(
                        "Retained at POTENTIAL_DARK_VESSEL tier to prevent unsupported legal accusations against vessels without established carriage mandates"
                    )
                    if nearest_distance_m is not None:
                        reasons.append(f"Nearest AIS transponder located {nearest_distance_m:.0f}m away")

            elif coverage_status == CoverageEvidenceStatusEnum.KNOWN_DEAD_ZONE:
                classification = VesselClassificationEnum.POTENTIAL_DARK_VESSEL
                dark_status = "UNCONFIRMED: Radar target located in known AIS receiver dead zone or shadow"
                carriage_notes = (
                    f"Carriage requirement is {carriage_requirement.value}; status unconfirmed due to VHF receiver shadow or dead zone."
                )
                reasons.append("Surveillance sector is identified as a known VHF receiver shadow or satellite coverage gap")
                reasons.append("Absence of AIS signal may be due to terrestrial propagation loss rather than transponder shutdown")
                if nearest_distance_m is not None:
                    reasons.append(f"Nearest AIS transponder located {nearest_distance_m:.0f}m away")

            else:
                # Coverage unavailable (DEFAULT)
                classification = VesselClassificationEnum.POTENTIAL_DARK_VESSEL
                dark_status = "Dark-vessel status cannot be confirmed: independent AIS receiver coverage information is unavailable."
                carriage_notes = (
                    f"Carriage requirement is {carriage_requirement.value}; dark status cannot be confirmed without verified receiver coverage."
                )
                reasons.append("Dark-vessel status cannot be confirmed: independent AIS receiver coverage information is unavailable.")
                reasons.append("Absence of AIS telemetry cannot establish non-cooperation without verified receiver reception evidence")
                if nearest_distance_m is not None:
                    reasons.append(f"No AIS transponder associated within search gate (nearest AIS at {nearest_distance_m:.0f}m)")
                else:
                    reasons.append("No AIS telemetry records available within scene temporal and spatial extent")

        return DarkVesselReport(
            sar_detection_id=sar_det.detection_id,
            detection_location=sar_det.location,
            sar_confidence=sar_det.confidence,
            estimated_length_m=sar_det.estimated_length_m,
            estimated_width_m=sar_det.estimated_width_m,
            estimated_heading_deg=sar_det.estimated_heading_deg,
            rcs_contrast_db=sar_det.rcs_contrast_db,
            nearest_ais_mmsi=nearest_mmsi,
            distance_to_nearest_ais_m=nearest_distance_m,
            classification=classification,
            carriage_requirement=carriage_requirement,
            carriage_determination_notes=carriage_notes,
            coverage_evidence=coverage_status,
            dark_confirmation_status=dark_status,
            classification_reasons=reasons,
            is_synthetic=sar_det.is_simulated_ground_truth,
        )

    def _build_unmatched_ais_target(
        self,
        ais_pos: InterpolatedAISPosition,
        location: Optional[GeoPoint] = None,
    ) -> UnmatchedAISTarget:
        """Construct record for an AIS transponder present in scene without radar detection."""
        possible_causes = [
            "Target length < 15m below radar resolution / detection threshold",
            "Rough sea clutter masking radar backscatter return",
            "Radar shadow or low grazing angle attenuation",
            "Potential AIS spoofing / ghost transmission without physical vessel",
        ]

        if ais_pos.is_extrapolated:
            possible_causes.append("Positional dead reckoning projected across unobserved maneuver")

        loc = location or GeoPoint(lat=ais_pos.latitude, lon=ais_pos.longitude)
        return UnmatchedAISTarget(
            mmsi=ais_pos.mmsi,
            vessel_name=ais_pos.vessel_name,
            interpolated_location=loc,
            vessel_type=ais_pos.vessel_type,
            sog=ais_pos.sog,
            cog=ais_pos.cog,
            length_m=ais_pos.length_m,
            classification=VesselClassificationEnum.UNMATCHED_AIS_GHOST,
            possible_causes=possible_causes,
            is_synthetic=ais_pos.is_synthetic,
        )
