"""Explainable multi-factor vessel suspicion scoring and polluter candidate ranking engine.

SCIENTIFIC & LEGAL SAFEGUARDS:
1. Suspicion scores represent operational investigative priority for coast guard and surveillance operators,
   NOT mathematical probability of legal guilt or proof of illegal discharge.
2. A high score must never be claimed or described as proof of pollution or discharge.
3. Proximity to a spill does not independently establish culpability.
4. Missing AIS is treated as a telemetry/coverage anomaly, NOT evidence of deliberate transponder shutdown.
5. Unknown vessel capability remains UNKNOWN with neutral scoring (0.0 pts); never assume unknown craft are tankers.
6. Look-alike slicks (biogenic films, low-wind calm areas) attenuate proximity influence by 50%.
7. Radar detections with confidence < 0.55 are overridden to INSUFFICIENT_EVIDENCE under presumption of innocence.
8. Attribution is strictly preliminary co-location; Phase 5 hydrodynamic drift modeling is required for physical source assessment.
"""

from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
import math

from core.contracts.correlation_contract import (
    AISCorrelationMatch,
    AISCorrelationResult,
    CorrelatedVessel,
    DarkVesselReport,
    InvestigativePriorityEnum,
    SuspicionScoreBreakdown,
    VesselClassificationEnum,
)
from core.contracts.detection_contract import OilSpillPolygon, OilSpillSeverityEnum, VesselDetection
from core.contracts.types import GeoPoint
from core.utils.geo import haversine_distance


class VesselSuspicionScorer:
    """Multi-factor candidate vessel suspicion scoring and priority ranking engine."""

    # 1. Proximity Scoring Constants (Max 40.0 pts)
    PROXIMITY_MAX_SCORE = 40.0
    PROXIMITY_IMMEDIATE_KM = 0.5
    PROXIMITY_MAX_KM = 8.0
    LOOK_ALIKE_ATTENUATION_FACTOR = 0.50

    # 2. Alignment Scoring Constants (Max 25.0 pts)
    ALIGNMENT_MAX_SCORE = 25.0
    ALIGNMENT_MIN_SCORE = 5.0
    ALIGNMENT_CO_LINEAR_DEG = 30.0
    ALIGNMENT_CROSS_DEG = 60.0

    # 3. Transponder Status Scoring Constants (Max 25.0 pts)
    TRANSPONDER_SUSPECTED_DARK_SCORE = 25.0
    TRANSPONDER_POTENTIAL_DARK_SCORE = 15.0
    TRANSPONDER_INTERMITTENT_SCORE = 8.0
    TRANSPONDER_COMPLIANT_SCORE = 0.0

    # 4. Capability Scoring Constants (Max 10.0 pts)
    CAPABILITY_TANKER_SCORE = 10.0
    CAPABILITY_LARGE_CARGO_SCORE = 7.0
    CAPABILITY_COASTAL_SCORE = 4.0
    CAPABILITY_SMALL_CRAFT_SCORE = 1.0
    CAPABILITY_UNKNOWN_SCORE = 0.0

    # Innocence Guardrail Threshold
    LOW_CONFIDENCE_THRESHOLD = 0.55

    @classmethod
    def compute_proximity_score(
        cls,
        distance_km: Optional[float],
        is_look_alike: bool = False,
    ) -> Tuple[float, bool, str]:
        """Compute spatial proximity score with biogenic look-alike attenuation.

        Args:
            distance_km: Distance in km between vessel and nearest slick centroid.
            is_look_alike: Flag indicating whether nearest slick exhibits look-alike characteristics.

        Returns:
            Tuple of (score [0.0 - 40.0], is_look_alike_dampened, reasoning_factor).
        """
        if distance_km is None:
            return 0.0, False, "PROXIMITY_NO_SPILL: No detected oil slicks in scene; proximity score 0.0/40.0"

        if distance_km <= cls.PROXIMITY_IMMEDIATE_KM:
            raw_score = cls.PROXIMITY_MAX_SCORE
        elif distance_km <= cls.PROXIMITY_MAX_KM:
            # Linear decay from 40.0 at 0.5km to 0.0 at 8.0km
            fraction = (distance_km - cls.PROXIMITY_IMMEDIATE_KM) / (cls.PROXIMITY_MAX_KM - cls.PROXIMITY_IMMEDIATE_KM)
            raw_score = cls.PROXIMITY_MAX_SCORE * (1.0 - fraction)
        else:
            raw_score = 0.0

        if is_look_alike:
            dampened_score = round(raw_score * cls.LOOK_ALIKE_ATTENUATION_FACTOR, 2)
            reason = (
                f"PROXIMITY_DAMPENED: Distance to nearest slick is {distance_km:.2f} km; "
                f"proximity influence attenuated by {int((1.0 - cls.LOOK_ALIKE_ATTENUATION_FACTOR) * 100)}% "
                f"due to look-alike / low-wind suspect status (score {dampened_score:.1f}/{cls.PROXIMITY_MAX_SCORE:.1f})"
            )
            return dampened_score, True, reason
        else:
            score = round(raw_score, 2)
            reason = (
                f"PROXIMITY: Distance to nearest confirmed slick is {distance_km:.2f} km "
                f"(score {score:.1f}/{cls.PROXIMITY_MAX_SCORE:.1f})"
            )
            return score, False, reason

    @classmethod
    def compute_alignment_score(
        cls,
        vessel_heading: Optional[float],
        slick_orientation: Optional[float],
    ) -> Tuple[float, str]:
        """Compute kinematic trajectory and heading alignment score against slick elongation axis.

        Accounts for 180° bidirectional symmetry of elongated slick axis.

        Args:
            vessel_heading: Vessel heading or Course Over Ground in degrees [0, 360).
            slick_orientation: Major elongation orientation axis in degrees [0, 360).

        Returns:
            Tuple of (score [0.0 - 25.0], reasoning_factor).
        """
        if vessel_heading is None or slick_orientation is None:
            return (
                0.0,
                "ALIGNMENT_UNDETERMINED: Vessel heading or slick elongation axis unavailable; neutral contribution (0.0/25.0 pts)",
            )

        # Angular delta considering 180° bidirectional axis symmetry
        diff = abs(vessel_heading - slick_orientation) % 180.0
        delta_theta = min(diff, 180.0 - diff)  # [0.0, 90.0]

        if delta_theta <= cls.ALIGNMENT_CO_LINEAR_DEG:
            score = cls.ALIGNMENT_MAX_SCORE
            reason = (
                f"ALIGNMENT_CO-LINEAR: Vessel heading ({vessel_heading:.1f}°) aligns with slick discharge axis "
                f"({slick_orientation:.1f}°) within delta={delta_theta:.1f}° <= {cls.ALIGNMENT_CO_LINEAR_DEG:.1f}° "
                f"(+{score:.1f} pts)"
            )
        elif delta_theta >= cls.ALIGNMENT_CROSS_DEG:
            score = cls.ALIGNMENT_MIN_SCORE
            reason = (
                f"ALIGNMENT_CROSS: Vessel heading ({vessel_heading:.1f}°) is transverse/perpendicular to slick axis "
                f"({slick_orientation:.1f}°) (delta={delta_theta:.1f}° >= {cls.ALIGNMENT_CROSS_DEG:.1f}°) "
                f"(+{score:.1f} pts)"
            )
        else:
            # Linear transition between 25.0 and 5.0 across 30° to 60°
            span = cls.ALIGNMENT_CROSS_DEG - cls.ALIGNMENT_CO_LINEAR_DEG
            frac = (delta_theta - cls.ALIGNMENT_CO_LINEAR_DEG) / span
            score = round(cls.ALIGNMENT_MAX_SCORE - frac * (cls.ALIGNMENT_MAX_SCORE - cls.ALIGNMENT_MIN_SCORE), 2)
            reason = (
                f"ALIGNMENT_OBLIQUE: Vessel heading ({vessel_heading:.1f}°) oblique to slick axis "
                f"({slick_orientation:.1f}°) (delta={delta_theta:.1f}°) (+{score:.1f} pts)"
            )

        return score, reason

    @classmethod
    def compute_transponder_score(
        cls,
        classification: VesselClassificationEnum,
        is_intermittent: bool = False,
    ) -> Tuple[float, str]:
        """Compute transponder reporting status score under scientific safeguards.

        Args:
            classification: Calibrated vessel classification tier.
            is_intermittent: Flag indicating telemetry gap or dead-reckoning extrapolation.

        Returns:
            Tuple of (score [0.0 - 25.0], reasoning_factor).
        """
        if classification == VesselClassificationEnum.SUSPECTED_DARK_VESSEL:
            score = cls.TRANSPONDER_SUSPECTED_DARK_SCORE
            reason = (
                f"TRANSPONDER_SUSPECTED_DARK: Non-reporting radar target in verified receiver coverage with statutory "
                f"carriage mandate (+{score:.1f} pts). Operational anomaly noted; does not independently prove deliberate tampering."
            )
        elif classification == VesselClassificationEnum.POTENTIAL_DARK_VESSEL:
            score = cls.TRANSPONDER_POTENTIAL_DARK_SCORE
            reason = (
                f"TRANSPONDER_POTENTIAL_DARK: Unassociated radar target lacking AIS in unconfirmed coverage (+{score:.1f} pts). "
                f"Presumption of innocence applies: non-reporting is an anomaly and does not imply deliberate evasion."
            )
        elif classification == VesselClassificationEnum.UNVERIFIED_RADAR_TARGET:
            score = 0.0
            reason = (
                "TRANSPONDER_UNVERIFIED_TARGET: Low radar confidence target; transponder evasion penalty prohibited "
                "under presumption of innocence (+0.0 pts)."
            )
        elif classification == VesselClassificationEnum.COOPERATIVE_VESSEL:
            if is_intermittent:
                score = cls.TRANSPONDER_INTERMITTENT_SCORE
                reason = (
                    f"TRANSPONDER_INTERMITTENT: Cooperative AIS target with dead-reckoning extrapolation or telemetry latency "
                    f"(+{score:.1f} pts)."
                )
            else:
                score = cls.TRANSPONDER_COMPLIANT_SCORE
                reason = "TRANSPONDER_COMPLIANT: Verified continuous AIS transponder broadcasts (+0.0 pts)."
        else:
            score = 0.0
            reason = "TRANSPONDER_NEUTRAL: Neutral transponder contribution (+0.0 pts)."

        return score, reason

    @classmethod
    def compute_capability_score(
        cls,
        vessel_type: Optional[str] = None,
        vessel_name: Optional[str] = None,
        length_m: Optional[float] = None,
    ) -> Tuple[float, str, str]:
        """Compute vessel cargo/bunker capability score under strict unknown neutrality rules.

        Args:
            vessel_type: Vessel classification string from AIS static broadcast if available.
            vessel_name: Vessel name string from AIS if available.
            length_m: Estimated or recorded hull length in meters.

        Returns:
            Tuple of (score [0.0 - 10.0], vessel_capability_classification, reasoning_factor).
        """
        t_str = (vessel_type or "").lower().strip()
        n_str = (vessel_name or "").lower().strip()

        # 1. Verified Tanker Profile (AIS type or confirmed name indicator)
        is_tanker = (
            "tanker" in t_str
            or "crude" in t_str
            or "oil" in t_str
            or "chemical" in t_str
            or "tanker" in n_str
            or n_str.startswith("mt ")
            or n_str.startswith("syn_mt_")
        )

        if is_tanker:
            return (
                cls.CAPABILITY_TANKER_SCORE,
                "TANKER",
                f"CAPABILITY_TANKER: Verified petroleum/chemical product tanker cargo capability (+{cls.CAPABILITY_TANKER_SCORE:.1f} pts).",
            )

        # 2. Large Commercial Cargo (Length >= 150m)
        is_large_commercial = (length_m is not None and length_m >= 150.0)
        is_cargo_type = any(k in t_str for k in ("cargo", "container", "bulk", "carrier", "freighter"))

        if is_cargo_type and is_large_commercial:
            return (
                cls.CAPABILITY_LARGE_CARGO_SCORE,
                "CARGO",
                f"CAPABILITY_LARGE_CARGO: Large commercial cargo vessel (length {length_m:.1f}m >= 150m) "
                f"with significant bunker fuel capacity (+{cls.CAPABILITY_LARGE_CARGO_SCORE:.1f} pts).",
            )
        elif is_large_commercial and not t_str:
            # Unidentified large radar target - MUST NOT be assumed to be a tanker
            return (
                cls.CAPABILITY_LARGE_CARGO_SCORE,
                "CARGO",
                f"CAPABILITY_LARGE_CARGO: Large commercial hull (length {length_m:.1f}m >= 150m) with significant "
                f"bunker capacity; tanker capability unverified (+{cls.CAPABILITY_LARGE_CARGO_SCORE:.1f} pts).",
            )

        # 3. Coastal Cargo / Tug / Fishing / Medium Craft (25m <= Length < 150m or explicit type)
        is_coastal_type = any(k in t_str for k in ("tug", "towing", "fishing", "trawler"))
        is_medium_length = (length_m is not None and 25.0 <= length_m < 150.0)

        if is_coastal_type or is_medium_length or (is_cargo_type and not is_large_commercial):
            len_str = f" (length {length_m:.1f}m)" if length_m is not None else ""
            return (
                cls.CAPABILITY_COASTAL_SCORE,
                "CARGO",
                f"CAPABILITY_COASTAL: Coastal commercial craft / tug / fishing vessel{len_str} (+{cls.CAPABILITY_COASTAL_SCORE:.1f} pts).",
            )

        # 4. Small Craft (Length < 25m or recreational type)
        is_small_craft = (
            (length_m is not None and 0.0 < length_m < 25.0)
            or any(k in t_str for k in ("pleasure", "yacht", "sailing", "recreation", "small craft"))
        )
        if is_small_craft:
            len_str = f" (length {length_m:.1f}m)" if length_m is not None else ""
            return (
                cls.CAPABILITY_SMALL_CRAFT_SCORE,
                "SMALL_CRAFT",
                f"CAPABILITY_SMALL_CRAFT: Small craft{len_str} with minimal bunker fuel capacity (+{cls.CAPABILITY_SMALL_CRAFT_SCORE:.1f} pts).",
            )

        # 5. Unknown Capability (Strict Unknown Neutrality)
        return (
            cls.CAPABILITY_UNKNOWN_SCORE,
            "UNKNOWN",
            "CAPABILITY_UNKNOWN: Vessel type and tonnage undetermined from radar scattering and telemetry; "
            "neutral score contribution (+0.0 pts). Presumption against assuming tanker class.",
        )

    @classmethod
    def determine_priority_level(
        cls,
        total_score: float,
        sar_confidence: float,
        classification: Optional[VesselClassificationEnum] = None,
    ) -> Tuple[InvestigativePriorityEnum, Optional[str]]:
        """Map total score to investigative priority tier under presumption of innocence guardrails."""
        if sar_confidence < cls.LOW_CONFIDENCE_THRESHOLD or classification == VesselClassificationEnum.UNVERIFIED_RADAR_TARGET:
            return (
                InvestigativePriorityEnum.INSUFFICIENT_EVIDENCE,
                f"EVIDENCE_GUARDRAIL: Radar detection confidence ({sar_confidence:.2f} < {cls.LOW_CONFIDENCE_THRESHOLD:.2f}) "
                f"is below investigative threshold; priority overridden to INSUFFICIENT_EVIDENCE under presumption of innocence.",
            )

        if total_score >= 75.0:
            level = InvestigativePriorityEnum.HIGH_PRIORITY
        elif total_score >= 50.0:
            level = InvestigativePriorityEnum.ELEVATED_PRIORITY
        elif total_score >= 25.0:
            level = InvestigativePriorityEnum.LOW_PRIORITY
        else:
            level = InvestigativePriorityEnum.UNASSOCIATED_TRAFFIC

        return level, None

    def score_candidate(
        self,
        vessel: VesselDetection,
        classification: VesselClassificationEnum,
        oil_spills: Sequence[OilSpillPolygon],
        matched_ais: Optional[AISCorrelationMatch] = None,
        is_intermittent: bool = False,
    ) -> Tuple[SuspicionScoreBreakdown, Optional[str], Optional[float]]:
        """Calculate complete explainable suspicion score breakdown for a single vessel detection.

        Args:
            vessel: Source SAR radar detection.
            classification: Calibrated vessel classification tier.
            oil_spills: List of oil spill polygons detected in the scene.
            matched_ais: Matched AIS cooperative record if associated.
            is_intermittent: True if cooperative vessel had large dead-reckoning extrapolation.

        Returns:
            Tuple of (SuspicionScoreBreakdown, nearest_spill_id, distance_to_spill_km).
        """
        reasoning_factors: List[str] = []

        # 1. Spatial Proximity to Nearest Slick
        nearest_spill: Optional[OilSpillPolygon] = None
        min_dist_km: Optional[float] = None

        if oil_spills:
            for spill in oil_spills:
                s_loc = spill.centroid_geo
                if s_loc is None and "coordinates" in spill.geometry:
                    # Fallback calculate centroid from polygon coordinates
                    coords = spill.geometry["coordinates"]
                    if coords and len(coords[0]) > 0:
                        ring = coords[0]
                        avg_lon = sum(pt[0] for pt in ring) / len(ring)
                        avg_lat = sum(pt[1] for pt in ring) / len(ring)
                        s_loc = GeoPoint(lat=avg_lat, lon=avg_lon)

                if s_loc is not None:
                    dist_km = haversine_distance(vessel.location, s_loc, unit="km")
                    if min_dist_km is None or dist_km < min_dist_km:
                        min_dist_km = dist_km
                        nearest_spill = spill

        is_look_alike = False
        if nearest_spill is not None:
            is_look_alike = (
                nearest_spill.is_look_alike_suspect
                or nearest_spill.severity in (OilSpillSeverityEnum.LOOK_ALIKE_SUSPECT.value, "LOOK_ALIKE_SUSPECT")
            )

        prox_score, is_dampened, prox_reason = self.compute_proximity_score(
            distance_km=min_dist_km,
            is_look_alike=is_look_alike,
        )
        reasoning_factors.append(prox_reason)

        # 2. Kinematic Alignment
        vessel_heading: Optional[float] = None
        if matched_ais is not None and matched_ais.heading_delta_deg is not None:
            # If cooperative, check AIS broadcast heading / SAR heading
            vessel_heading = vessel.estimated_heading_deg
        elif vessel.estimated_heading_deg is not None:
            vessel_heading = vessel.estimated_heading_deg

        slick_orientation = nearest_spill.orientation_deg if nearest_spill else None
        align_score, align_reason = self.compute_alignment_score(
            vessel_heading=vessel_heading,
            slick_orientation=slick_orientation,
        )
        reasoning_factors.append(align_reason)

        # 3. Transponder Reporting Status
        transponder_score, transponder_reason = self.compute_transponder_score(
            classification=classification,
            is_intermittent=is_intermittent,
        )
        reasoning_factors.append(transponder_reason)

        # 4. Capability Profile
        vessel_type = matched_ais.vessel_type if matched_ais else None
        vessel_name = matched_ais.vessel_name if matched_ais else None
        length_m = vessel.estimated_length_m

        cap_score, cap_class, cap_reason = self.compute_capability_score(
            vessel_type=vessel_type,
            vessel_name=vessel_name,
            length_m=length_m,
        )
        reasoning_factors.append(cap_reason)

        # Total Aggregation
        total_score = round(prox_score + align_score + transponder_score + cap_score, 2)
        total_score = max(0.0, min(100.0, total_score))

        # Priority Level & Presumption of Innocence
        priority_level, guardrail_reason = self.determine_priority_level(
            total_score=total_score,
            sar_confidence=vessel.confidence,
            classification=classification,
        )
        if guardrail_reason:
            reasoning_factors.append(guardrail_reason)

        reasoning_factors.append(
            f"PRIORITY_LEVEL: Assigned {priority_level.value} (total_score={total_score:.1f}/100.0). "
            f"PRELIMINARY INVESTIGATIVE PRIORITY ONLY - NOT PROOF OF DISCHARGE OR GUILT."
        )

        breakdown = SuspicionScoreBreakdown(
            proximity_score=prox_score,
            alignment_score=align_score,
            transponder_status_score=transponder_score,
            vessel_capability_score=cap_score,
            total_score=total_score,
            priority_level=priority_level,
            vessel_capability_classification=cap_class,
            is_look_alike_dampened=is_dampened,
            reasoning_factors=reasoning_factors,
        )

        nearest_spill_id = nearest_spill.spill_id if nearest_spill else None
        return breakdown, nearest_spill_id, min_dist_km

    def score_and_rank_candidates(
        self,
        sar_detections: Sequence[VesselDetection],
        correlation_result: AISCorrelationResult,
        oil_spills: Sequence[OilSpillPolygon],
    ) -> Tuple[List[CorrelatedVessel], List[CorrelatedVessel]]:
        """Score all detected vessels in the scene and return deterministic priority-ranked list.

        Args:
            sar_detections: List of detected radar targets.
            correlation_result: Output of AISCorrelator containing matches and dark vessel reports.
            oil_spills: List of oil spill polygons in the scene.

        Returns:
            Tuple of:
                correlated_vessels: List of all vessels with scores.
                priority_ranked_vessels: Vessels sorted deterministically by score descending.
        """
        match_by_sar = {m.sar_detection_id: m for m in correlation_result.matches}
        dark_by_sar = {d.sar_detection_id: d for d in correlation_result.dark_vessels}

        correlated_list: List[CorrelatedVessel] = []

        for vessel in sar_detections:
            matched_ais = match_by_sar.get(vessel.detection_id)
            dark_report = dark_by_sar.get(vessel.detection_id)

            if matched_ais is not None:
                classification = matched_ais.classification
                mmsi = matched_ais.mmsi
                vessel_name = matched_ais.vessel_name
                vessel_type = matched_ais.vessel_type
                is_intermittent = any(
                    "DEAD_RECKONING" in f or "EXTRAPOLATION" in f
                    for f in matched_ais.explainability_flags
                )
            elif dark_report is not None:
                classification = dark_report.classification
                mmsi = None
                vessel_name = None
                vessel_type = None
                is_intermittent = False
            else:
                classification = VesselClassificationEnum.POTENTIAL_DARK_VESSEL
                mmsi = None
                vessel_name = None
                vessel_type = None
                is_intermittent = False

            breakdown, spill_id, dist_km = self.score_candidate(
                vessel=vessel,
                classification=classification,
                oil_spills=oil_spills,
                matched_ais=matched_ais,
                is_intermittent=is_intermittent,
            )

            is_synth = vessel.is_simulated_ground_truth or (matched_ais.is_synthetic if matched_ais else False)

            correlated_vessel = CorrelatedVessel(
                vessel_id=vessel.detection_id,
                mmsi=mmsi,
                vessel_name=vessel_name,
                vessel_type=vessel_type,
                location=vessel.location,
                classification=classification,
                nearest_spill_id=spill_id,
                distance_to_spill_km=round(dist_km, 3) if dist_km is not None else None,
                priority=breakdown,
                is_synthetic=is_synth,
            )
            correlated_list.append(correlated_vessel)

        # Deterministic ranking:
        # 1. Total suspicion score descending
        # 2. Distance to nearest spill ascending (closer vessel breaks score ties)
        # 3. Vessel ID ascending (deterministic string tie-breaking)
        ranked_list = sorted(
            correlated_list,
            key=lambda cv: (
                -cv.priority.total_score,
                cv.distance_to_spill_km if cv.distance_to_spill_km is not None else float("inf"),
                cv.vessel_id,
            ),
        )

        return correlated_list, ranked_list
