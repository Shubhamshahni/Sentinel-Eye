"""Vessel track to backward drift origin compatibility scoring and evidentiary analysis.

Evaluates spatio-temporal intersection between historical AIS vessel tracks and backward-projected
oil spill origin uncertainty cones:
1. Calculates Closest Point of Approach (CPA) distance and timestamp.
2. Evaluates joint spatial uncertainty combining vessel position uncertainty and backward origin cone uncertainty:
   sigma_joint(t) = sqrt(sigma_vessel^2(t) + sigma_origin^2(t))
3. Computes normalized uncertainty ratio chi_CPA = d_CPA / sigma_joint.
4. Derives explainable exponential drift compatibility score S_drift in [0, 100].
5. Preserves strict separation between Phase 4 instantaneous suspicion priority and Phase 5 drift compatibility.
6. Preserves presumption of innocence: trajectory proximity represents hydrodynamic consistency, NOT proof of discharge.
"""

from datetime import datetime, timezone
import math
from typing import List, Optional, Tuple

from core.ais.interpolator import AISTrackInterpolator
from core.contracts.ais_contract import AISTrack, InterpolatedAISPosition
from core.contracts.drift_contract import (
    BackwardSimulationResult,
    DriftCompatibilityTierEnum,
    VesselDriftCompatibility,
)
from core.contracts.types import GeoPoint
from core.utils.geo import haversine_distance


class DriftTrackCompatibilityAnalyzer:
    """Evaluates compatibility between historical AIS vessel tracks and backward origin cones."""

    def __init__(
        self,
        suspicion_weight: float = 0.40,
        drift_weight: float = 0.60,
    ) -> None:
        """Initialize drift compatibility analyzer.

        Args:
            suspicion_weight: Weight assigned to Phase 4 instantaneous suspicion score (default 0.40).
            drift_weight: Weight assigned to Phase 5 drift compatibility score (default 0.60).
        """
        total = suspicion_weight + drift_weight
        if total <= 0.0:
            self.suspicion_weight = 0.40
            self.drift_weight = 0.60
        else:
            self.suspicion_weight = round(suspicion_weight / total, 4)
            self.drift_weight = round(drift_weight / total, 4)

    def evaluate_vessel_track(
        self,
        vessel_id: str,
        track: Optional[AISTrack],
        backward_result: BackwardSimulationResult,
        instantaneous_proximity_km: Optional[float] = None,
        instantaneous_score: Optional[float] = None,
        vessel_name: Optional[str] = None,
        vessel_type: Optional[str] = None,
        mmsi: Optional[int] = None,
    ) -> VesselDriftCompatibility:
        """Evaluate historical AIS track compatibility against backward possible-source-origin corridor.

        Args:
            vessel_id: Vessel identifier (e.g. SAR detection ID or MMSI string).
            track: Historical AISTrack containing chronological AIS records, or None.
            backward_result: Result from BackwardTrajectorySimulator.
            instantaneous_proximity_km: Distance to slick at T_SAR from Phase 4 in km.
            instantaneous_score: Phase 4 suspicion score (0-100).
            vessel_name: Optional vessel name override.
            vessel_type: Optional vessel type override.
            mmsi: Optional MMSI override.

        Returns:
            VesselDriftCompatibility with independent scores, joint uncertainty, and evidentiary contrast.
        """
        # Resolve identity attributes
        eff_mmsi = mmsi or (track.mmsi if track else None)
        eff_name = vessel_name or (track.vessel_name if track else None)

        # 1. Handle missing track (e.g. dark vessel with no AIS telemetry)
        if track is None or not track.records:
            return self._build_missing_track_result(
                vessel_id=vessel_id,
                mmsi=eff_mmsi,
                vessel_name=eff_name,
                vessel_type=vessel_type,
                instantaneous_proximity_km=instantaneous_proximity_km,
                instantaneous_score=instantaneous_score,
            )

        # 2. Extract backward trajectory horizon
        steps = backward_result.trajectory.steps
        if not steps:
            return self._build_missing_track_result(
                vessel_id=vessel_id,
                mmsi=eff_mmsi,
                vessel_name=eff_name,
                vessel_type=vessel_type,
                instantaneous_proximity_km=instantaneous_proximity_km,
                instantaneous_score=instantaneous_score,
                reason="Backward drift trajectory contains zero simulation steps.",
            )

        t_sar = backward_result.detection_time
        t_lookback_earliest = min(s.timestamp for s in steps)
        t_lookback_latest = max(s.timestamp for s in steps)

        # Ensure UTC timezones for comparison
        trk_start = track.start_time
        trk_end = track.end_time
        if trk_start.tzinfo is None:
            trk_start = trk_start.replace(tzinfo=timezone.utc)
        if trk_end.tzinfo is None:
            trk_end = trk_end.replace(tzinfo=timezone.utc)

        # 3. Check temporal overlap between vessel track and backward lookback window
        # Overlap requires track end >= lookback earliest and track start <= lookback latest
        if trk_end < t_lookback_earliest or trk_start > t_lookback_latest:
            return self._build_disjoint_track_result(
                vessel_id=vessel_id,
                mmsi=eff_mmsi,
                vessel_name=eff_name,
                vessel_type=vessel_type,
                trk_start=trk_start,
                trk_end=trk_end,
                t_min=t_lookback_earliest,
                t_max=t_lookback_latest,
                instantaneous_proximity_km=instantaneous_proximity_km,
                instantaneous_score=instantaneous_score,
            )

        # 4. Step-by-step spatio-temporal intersection
        candidates_at_steps: List[Tuple[float, datetime, GeoPoint, GeoPoint, float, float, float, Optional[float], bool, bool]] = []

        for step in steps:
            t_step = step.timestamp
            # Skip steps outside track time span plus max interpolation window (45 min)
            if t_step < (trk_start - AISTrackInterpolator.filter_track_window.__defaults__[0] if False else trk_start):
                # Check if within search window
                pass

            interp = AISTrackInterpolator.interpolate_track(
                track=track,
                target_time=t_step,
                max_window_minutes=45.0,
                max_extrapolation_seconds=900.0,
            )

            if interp is not None:
                p_vessel = GeoPoint(lat=round(float(interp.latitude), 6), lon=round(float(interp.longitude), 6))
                p_origin = step.centroid

                dist_m = haversine_distance(p_vessel, p_origin, unit="m")
                sigma_v_m = max(10.0, float(interp.estimated_uncertainty_radius_m))
                sigma_orig_m = max(50.0, float(step.uncertainty_radius_m))
                sigma_joint_m = math.sqrt(sigma_v_m ** 2 + sigma_orig_m ** 2)

                candidates_at_steps.append((
                    dist_m,
                    t_step,
                    p_vessel,
                    p_origin,
                    sigma_v_m,
                    sigma_orig_m,
                    sigma_joint_m,
                    interp.reporting_interval_seconds,
                    interp.is_extrapolated,
                    interp.is_stale,
                ))

        # 5. If no steps could be interpolated due to gaps
        if not candidates_at_steps:
            return self._build_unverifiable_gap_result(
                vessel_id=vessel_id,
                mmsi=eff_mmsi,
                vessel_name=eff_name,
                vessel_type=vessel_type,
                instantaneous_proximity_km=instantaneous_proximity_km,
                instantaneous_score=instantaneous_score,
            )

        # 6. Find Closest Point of Approach (CPA)
        cpa_eval = min(candidates_at_steps, key=lambda c: c[0])
        (
            min_dist_m,
            cpa_time,
            cpa_vessel_loc,
            cpa_origin_loc,
            sigma_v_m,
            sigma_orig_m,
            sigma_joint_m,
            rep_gap_s,
            is_extrap,
            is_stale,
        ) = cpa_eval

        cpa_dist_km = round(min_dist_m / 1000.0, 3)
        vessel_unc_km = round(sigma_v_m / 1000.0, 3)
        origin_unc_km = round(sigma_orig_m / 1000.0, 3)
        joint_unc_km = round(sigma_joint_m / 1000.0, 3)

        # 7. Normalized uncertainty ratio chi_CPA = d_CPA / sigma_joint
        chi_cpa = round(min_dist_m / max(1.0, sigma_joint_m), 2)

        # 8. Drift compatibility score S_drift in [0, 100]
        # Exponential Gaussian decay: S = 100 * exp(-0.5 * chi^2)
        drift_score = round(min(100.0, max(0.0, 100.0 * math.exp(-0.5 * (chi_cpa ** 2)))), 1)

        # 9. Assign categorical compatibility tier
        if is_stale or (rep_gap_s is not None and rep_gap_s > 3600.0):
            tier = DriftCompatibilityTierEnum.UNVERIFIABLE_HISTORICAL_TRACK
        elif drift_score >= 75.0 or chi_cpa <= 1.0:
            tier = DriftCompatibilityTierEnum.DRIFT_HIGHLY_COMPATIBLE
        elif drift_score >= 50.0 or chi_cpa <= 2.0:
            tier = DriftCompatibilityTierEnum.DRIFT_PLAUSIBLE
        elif drift_score >= 20.0 or chi_cpa <= 3.0:
            tier = DriftCompatibilityTierEnum.DRIFT_UNLIKELY
        else:
            tier = DriftCompatibilityTierEnum.DRIFT_INCOMPATIBLE

        # 10. Compute combined investigative score (preserving both raw scores)
        if instantaneous_score is not None:
            combined_score = round(
                self.suspicion_weight * instantaneous_score + self.drift_weight * drift_score,
                1,
            )
        else:
            combined_score = drift_score

        # 11. Formulate evidentiary contrast narrative
        inst_dist_str = f"{instantaneous_proximity_km:.2f}" if instantaneous_proximity_km is not None else "N/A"
        inst_score_str = f"{instantaneous_score:.1f}" if instantaneous_score is not None else "N/A"
        cpa_time_str = cpa_time.strftime("%Y-%m-%d %H:%M:%S UTC")

        evidentiary_contrast = (
            f"At radar observation T_SAR ({t_sar.strftime('%H:%M:%S UTC')}), instantaneous distance was {inst_dist_str} km "
            f"(suspicion score {inst_score_str}/100). Reconstructed historical CPA occurred at {cpa_time_str} with distance "
            f"{cpa_dist_km:.2f} km against the backward origin cone (joint uncertainty ±{joint_unc_km:.2f} km, normalized ratio "
            f"chi={chi_cpa:.2f}), yielding a drift compatibility score of {drift_score:.1f}/100 ({tier.value}). "
            f"Drift compatibility measures hydrodynamic spatio-temporal alignment; it is not proof of illegal discharge or legal guilt."
        )

        reasoning_factors = [
            f"Closest Point of Approach: {cpa_dist_km:.2f} km at {cpa_time_str}",
            f"Joint spatial uncertainty at CPA: ±{joint_unc_km:.2f} km (vessel: ±{vessel_unc_km:.2f} km, origin: ±{origin_unc_km:.2f} km)",
            f"Normalized CPA uncertainty ratio: chi_CPA = {chi_cpa:.2f}",
            f"Drift compatibility score: {drift_score:.1f}/100 ({tier.value})",
        ]
        if is_extrap:
            reasoning_factors.append("CPA position evaluated via forward dead-reckoning extrapolation (within 15-minute statutory limit)")
        if rep_gap_s is not None and rep_gap_s > 600.0:
            reasoning_factors.append(f"Extended AIS transmission interval near CPA: {rep_gap_s:.0f} seconds")
        reasoning_factors.append("Presumption of innocence: trajectory compatibility reflects oceanographic consistency, not proof of discharge")

        return VesselDriftCompatibility(
            vessel_id=vessel_id,
            mmsi=eff_mmsi,
            vessel_name=eff_name,
            vessel_type=vessel_type,
            cpa_time=cpa_time,
            cpa_distance_km=cpa_dist_km,
            vessel_location_at_cpa=cpa_vessel_loc,
            origin_location_at_cpa=cpa_origin_loc,
            vessel_uncertainty_km=vessel_unc_km,
            origin_uncertainty_km=origin_unc_km,
            joint_uncertainty_km=joint_unc_km,
            cpa_normalized_ratio=chi_cpa,
            drift_compatibility_score=drift_score,
            compatibility_tier=tier,
            instantaneous_distance_km=instantaneous_proximity_km,
            instantaneous_suspicion_score=instantaneous_score,
            combined_investigative_score=combined_score,
            reporting_gap_seconds=rep_gap_s,
            is_extrapolated=is_extrap,
            evidentiary_contrast=evidentiary_contrast,
            reasoning_factors=reasoning_factors,
            is_synthetic=True,
            provenance="SYNTHETIC_SIMULATION",
        )

    def _build_missing_track_result(
        self,
        vessel_id: str,
        mmsi: Optional[int],
        vessel_name: Optional[str],
        vessel_type: Optional[str],
        instantaneous_proximity_km: Optional[float],
        instantaneous_score: Optional[float],
        reason: Optional[str] = None,
    ) -> VesselDriftCompatibility:
        """Create fallback result for vessels without AIS telemetry."""
        note = reason or "No historical AIS telemetry available for backward origin intersection."
        combined = round(self.suspicion_weight * instantaneous_score, 1) if instantaneous_score is not None else None

        return VesselDriftCompatibility(
            vessel_id=vessel_id,
            mmsi=mmsi,
            vessel_name=vessel_name,
            vessel_type=vessel_type,
            drift_compatibility_score=0.0,
            compatibility_tier=DriftCompatibilityTierEnum.UNVERIFIABLE_HISTORICAL_TRACK,
            instantaneous_distance_km=instantaneous_proximity_km,
            instantaneous_suspicion_score=instantaneous_score,
            combined_investigative_score=combined,
            evidentiary_contrast=(
                "Vessel lacks historical AIS telemetry. Trajectory compatibility cannot be evaluated; "
                "classified as unverifiable under presumption of innocence. Non-reporting is an operational observation, "
                "not evidence of presence in the origin cone."
            ),
            reasoning_factors=[
                note,
                "Attribution aborted under presumption of innocence; lack of track data does not imply discharge.",
            ],
            is_synthetic=True,
            provenance="SYNTHETIC_SIMULATION",
        )

    def _build_disjoint_track_result(
        self,
        vessel_id: str,
        mmsi: Optional[int],
        vessel_name: Optional[str],
        vessel_type: Optional[str],
        trk_start: datetime,
        trk_end: datetime,
        t_min: datetime,
        t_max: datetime,
        instantaneous_proximity_km: Optional[float],
        instantaneous_score: Optional[float],
    ) -> VesselDriftCompatibility:
        """Create result for AIS tracks temporally disjoint from the drift lookback window."""
        combined = round(self.suspicion_weight * instantaneous_score, 1) if instantaneous_score is not None else None

        return VesselDriftCompatibility(
            vessel_id=vessel_id,
            mmsi=mmsi,
            vessel_name=vessel_name,
            vessel_type=vessel_type,
            drift_compatibility_score=0.0,
            compatibility_tier=DriftCompatibilityTierEnum.UNVERIFIABLE_HISTORICAL_TRACK,
            instantaneous_distance_km=instantaneous_proximity_km,
            instantaneous_suspicion_score=instantaneous_score,
            combined_investigative_score=combined,
            evidentiary_contrast=(
                f"Historical AIS track ({trk_start.strftime('%Y-%m-%d %H:%M')} to {trk_end.strftime('%H:%M UTC')}) is temporally disjoint "
                f"with no overlap in the drift lookback window ({t_min.strftime('%H:%M')} to {t_max.strftime('%H:%M UTC')}). "
                "Lack of temporal overlap constitutes an unverifiable track rather than trajectory incompatibility."
            ),
            reasoning_factors=[
                f"AIS track temporal coverage ({trk_start.strftime('%Y-%m-%d %H:%M')} - {trk_end.strftime('%H:%M')}) is disjoint from drift lookback",
                "Attribution aborted under presumption of innocence; temporal mismatch precludes hydrodynamic evaluation",
            ],
            is_synthetic=True,
            provenance="SYNTHETIC_SIMULATION",
        )

    def _build_unverifiable_gap_result(
        self,
        vessel_id: str,
        mmsi: Optional[int],
        vessel_name: Optional[str],
        vessel_type: Optional[str],
        instantaneous_proximity_km: Optional[float],
        instantaneous_score: Optional[float],
    ) -> VesselDriftCompatibility:
        """Create result when AIS reports have gaps too large to interpolate."""
        combined = round(self.suspicion_weight * instantaneous_score, 1) if instantaneous_score is not None else None

        return VesselDriftCompatibility(
            vessel_id=vessel_id,
            mmsi=mmsi,
            vessel_name=vessel_name,
            vessel_type=vessel_type,
            drift_compatibility_score=0.0,
            compatibility_tier=DriftCompatibilityTierEnum.UNVERIFIABLE_HISTORICAL_TRACK,
            instantaneous_distance_km=instantaneous_proximity_km,
            instantaneous_suspicion_score=instantaneous_score,
            combined_investigative_score=combined,
            evidentiary_contrast=(
                "AIS track has reporting gaps exceeding statutory dead-reckoning extrapolation limits (> 15 minutes) "
                "across the lookback horizon. Reconstructing CPA is precluded under presumption of innocence."
            ),
            reasoning_factors=[
                "Reporting gaps exceed statutory dead-reckoning extrapolation limit (900 seconds)",
                "Presumption of innocence: extrapolation refused to avoid spurious trajectory attribution",
            ],
            is_synthetic=True,
            provenance="SYNTHETIC_SIMULATION",
        )
