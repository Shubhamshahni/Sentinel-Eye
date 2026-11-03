"""Unit tests for Multi-Factor Suspicion Scoring & Candidate Polluter Ranking (Plan 04-03).

Validates:
1. Spatial proximity scoring with biogenic look-alike 50% attenuation.
2. Trajectory & heading alignment scoring with 180° bidirectional symmetry.
3. Transponder reporting status scoring across calibrated 5-tier classification hierarchy.
4. Vessel capability profiling with strict unknown capability neutrality (0.0 pts).
5. Presumption of innocence guardrails on low-confidence radar returns (< 0.55).
6. Deterministic tie-breaking and priority candidate ranking.
7. Explanatory reasoning factors and synthetic provenance preservation.
"""

from datetime import datetime, timezone
import pytest

from core.ais.scorer import VesselSuspicionScorer
from core.contracts.correlation_contract import (
    AISCorrelationMatch,
    AISCorrelationResult,
    CorrelatedVessel,
    CoverageEvidenceStatusEnum,
    DarkVesselReport,
    InvestigativePriorityEnum,
    SuspicionScoreBreakdown,
    VesselClassificationEnum,
)
from core.contracts.detection_contract import OilSpillPolygon, OilSpillSeverityEnum, VesselDetection
from core.contracts.types import GeoPoint


# ============================================================================
# Helpers
# ============================================================================


def make_test_vessel(
    vessel_id: str = "VESSEL_01",
    lat: float = 1.2500,
    lon: float = 103.8500,
    confidence: float = 0.85,
    length_m: float = 100.0,
    heading_deg: float = 45.0,
    is_synthetic: bool = True,
) -> VesselDetection:
    """Helper to create a test SAR VesselDetection."""
    return VesselDetection(
        detection_id=vessel_id,
        confidence=confidence,
        bbox=(100.0, 100.0, 120.0, 120.0),
        location=GeoPoint(lat=lat, lon=lon),
        estimated_length_m=length_m,
        estimated_heading_deg=heading_deg,
        is_simulated_ground_truth=is_synthetic,
    )


def make_test_spill(
    spill_id: str = "SPILL_01",
    lat: float = 1.2500,
    lon: float = 103.8500,
    orientation_deg: float = 45.0,
    is_look_alike: bool = False,
    severity: str = "HEAVY",
) -> OilSpillPolygon:
    """Helper to create a test OilSpillPolygon."""
    return OilSpillPolygon(
        spill_id=spill_id,
        confidence=0.88,
        geometry={
            "type": "Polygon",
            "coordinates": [
                [
                    [lon - 0.005, lat - 0.005],
                    [lon + 0.005, lat - 0.005],
                    [lon + 0.005, lat + 0.005],
                    [lon - 0.005, lat + 0.005],
                    [lon - 0.005, lat - 0.005],
                ]
            ],
        },
        area_sq_km=0.5,
        detection_time=datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc),
        centroid_geo=GeoPoint(lat=lat, lon=lon),
        orientation_deg=orientation_deg,
        is_look_alike_suspect=is_look_alike,
        severity=severity,
    )


# ============================================================================
# 1. Proximity Scoring & Look-Alike Attenuation Tests
# ============================================================================


def test_proximity_score_immediate():
    """Verify maximum score (40.0) within immediate vicinity (<= 0.5 km)."""
    score, dampened, reason = VesselSuspicionScorer.compute_proximity_score(distance_km=0.2)
    assert score == 40.0
    assert dampened is False
    assert "PROXIMITY:" in reason

    score_edge, _, _ = VesselSuspicionScorer.compute_proximity_score(distance_km=0.5)
    assert score_edge == 40.0


def test_proximity_score_linear_decay():
    """Verify linear decay between 0.5 km and 8.0 km."""
    # Midpoint: 0.5 + 7.5 / 2 = 4.25 km -> expected score = 20.0
    score, dampened, _ = VesselSuspicionScorer.compute_proximity_score(distance_km=4.25)
    assert pytest.approx(score, rel=1e-2) == 20.0
    assert dampened is False


def test_proximity_score_distant_cutoff():
    """Verify distant vessel (> 8.0 km) receives zero proximity points."""
    score, dampened, _ = VesselSuspicionScorer.compute_proximity_score(distance_km=8.1)
    assert score == 0.0
    assert dampened is False


def test_proximity_score_no_spill():
    """Verify neutral 0.0 score when no spills are present in scene."""
    score, dampened, reason = VesselSuspicionScorer.compute_proximity_score(distance_km=None)
    assert score == 0.0
    assert dampened is False
    assert "PROXIMITY_NO_SPILL" in reason


def test_look_alike_proximity_attenuation():
    """Verify 50% attenuation when nearest slick is a biogenic/calm look-alike."""
    # At 0.4 km, standard score is 40.0; look-alike must attenuate to 20.0
    score, dampened, reason = VesselSuspicionScorer.compute_proximity_score(
        distance_km=0.4,
        is_look_alike=True,
    )
    assert score == 20.0
    assert dampened is True
    assert "PROXIMITY_DAMPENED" in reason
    assert "attenuated by 50%" in reason


# ============================================================================
# 2. Heading & Trajectory Alignment Scoring Tests
# ============================================================================


def test_alignment_score_co_linear():
    """Verify maximum alignment score (25.0) when heading aligns within 30°."""
    # Vessel heading 45°, slick orientation 55° -> delta = 10° <= 30°
    score, reason = VesselSuspicionScorer.compute_alignment_score(
        vessel_heading=45.0,
        slick_orientation=55.0,
    )
    assert score == 25.0
    assert "ALIGNMENT_CO-LINEAR" in reason


def test_alignment_score_180_ambiguity_symmetry():
    """Verify 180° bidirectional axis symmetry is handled correctly."""
    # Vessel heading 225°, slick orientation 45° -> delta = 0° along axis
    score, reason = VesselSuspicionScorer.compute_alignment_score(
        vessel_heading=225.0,
        slick_orientation=45.0,
    )
    assert score == 25.0
    assert "ALIGNMENT_CO-LINEAR" in reason


def test_alignment_score_transverse_perpendicular():
    """Verify minimum alignment score (5.0) when trajectory is perpendicular (>= 60°)."""
    # Vessel heading 135°, slick orientation 45° -> delta = 90° >= 60°
    score, reason = VesselSuspicionScorer.compute_alignment_score(
        vessel_heading=135.0,
        slick_orientation=45.0,
    )
    assert score == 5.0
    assert "ALIGNMENT_CROSS" in reason


def test_alignment_score_oblique_interpolation():
    """Verify smooth linear interpolation between 30° and 60°."""
    # Midpoint at 45° -> span is 30 to 60 (halfway) -> score should be 15.0
    score, reason = VesselSuspicionScorer.compute_alignment_score(
        vessel_heading=90.0,
        slick_orientation=45.0,
    )
    assert pytest.approx(score, rel=1e-2) == 15.0
    assert "ALIGNMENT_OBLIQUE" in reason


def test_alignment_score_undetermined_neutrality():
    """Verify missing heading or slick orientation yields neutral 0.0 pts."""
    score, reason = VesselSuspicionScorer.compute_alignment_score(
        vessel_heading=None,
        slick_orientation=45.0,
    )
    assert score == 0.0
    assert "ALIGNMENT_UNDETERMINED" in reason


# ============================================================================
# 3. Transponder Reporting Status Scoring Tests
# ============================================================================


def test_transponder_score_suspected_dark():
    """Verify suspected dark vessel with verified coverage receives 25.0 pts."""
    score, reason = VesselSuspicionScorer.compute_transponder_score(
        classification=VesselClassificationEnum.SUSPECTED_DARK_VESSEL,
    )
    assert score == 25.0
    assert "TRANSPONDER_SUSPECTED_DARK" in reason
    assert "does not independently prove deliberate tampering" in reason


def test_transponder_score_potential_dark():
    """Verify potential dark vessel with unconfirmed coverage receives 15.0 pts."""
    score, reason = VesselSuspicionScorer.compute_transponder_score(
        classification=VesselClassificationEnum.POTENTIAL_DARK_VESSEL,
    )
    assert score == 15.0
    assert "TRANSPONDER_POTENTIAL_DARK" in reason
    assert "Presumption of innocence applies" in reason


def test_transponder_score_cooperative_compliant():
    """Verify fully compliant cooperative vessel receives 0.0 pts."""
    score, reason = VesselSuspicionScorer.compute_transponder_score(
        classification=VesselClassificationEnum.COOPERATIVE_VESSEL,
        is_intermittent=False,
    )
    assert score == 0.0
    assert "TRANSPONDER_COMPLIANT" in reason


def test_transponder_score_cooperative_intermittent():
    """Verify cooperative vessel with large extrapolation gap receives 8.0 pts."""
    score, reason = VesselSuspicionScorer.compute_transponder_score(
        classification=VesselClassificationEnum.COOPERATIVE_VESSEL,
        is_intermittent=True,
    )
    assert score == 8.0
    assert "TRANSPONDER_INTERMITTENT" in reason


def test_transponder_score_unverified_target_protected():
    """Verify unverified radar target (< 0.50 conf) receives 0.0 transponder penalty."""
    score, reason = VesselSuspicionScorer.compute_transponder_score(
        classification=VesselClassificationEnum.UNVERIFIED_RADAR_TARGET,
    )
    assert score == 0.0
    assert "TRANSPONDER_UNVERIFIED_TARGET" in reason
    assert "evasion penalty prohibited" in reason


# ============================================================================
# 4. Capability Profiling & Strict Unknown Neutrality Tests
# ============================================================================


def test_capability_score_verified_tanker():
    """Verify verified crude/product tanker receives 10.0 pts."""
    score, cat, reason = VesselSuspicionScorer.compute_capability_score(
        vessel_type="Crude Oil Tanker",
        length_m=280.0,
    )
    assert score == 10.0
    assert cat == "TANKER"
    assert "CAPABILITY_TANKER" in reason


def test_capability_score_large_cargo():
    """Verify large commercial cargo vessel (>= 150m) receives 7.0 pts."""
    score, cat, reason = VesselSuspicionScorer.compute_capability_score(
        vessel_type="Container Ship",
        length_m=220.0,
    )
    assert score == 7.0
    assert cat == "CARGO"
    assert "CAPABILITY_LARGE_CARGO" in reason


def test_capability_score_large_radar_target_not_assumed_tanker():
    """Verify an unidentified large radar target (250m) is NOT assumed to be a tanker."""
    score, cat, reason = VesselSuspicionScorer.compute_capability_score(
        vessel_type=None,
        length_m=250.0,
    )
    assert score == 7.0
    assert cat == "CARGO"  # Not TANKER!
    assert "tanker capability unverified" in reason


def test_capability_score_coastal_and_fishing():
    """Verify coastal commercial or fishing craft receives 4.0 pts."""
    score, cat, reason = VesselSuspicionScorer.compute_capability_score(
        vessel_type="Fishing",
        length_m=35.0,
    )
    assert score == 4.0
    assert cat == "CARGO"
    assert "CAPABILITY_COASTAL" in reason


def test_capability_score_small_craft():
    """Verify small craft (< 25m) receives 1.0 pts."""
    score, cat, reason = VesselSuspicionScorer.compute_capability_score(
        vessel_type="Pleasure Craft",
        length_m=18.0,
    )
    assert score == 1.0
    assert cat == "SMALL_CRAFT"
    assert "CAPABILITY_SMALL_CRAFT" in reason


def test_capability_score_unknown_neutrality():
    """Verify undetermined vessel capability assigns neutral 0.0 pts and tags UNKNOWN."""
    score, cat, reason = VesselSuspicionScorer.compute_capability_score(
        vessel_type=None,
        vessel_name=None,
        length_m=None,
    )
    assert score == 0.0
    assert cat == "UNKNOWN"
    assert "CAPABILITY_UNKNOWN" in reason
    assert "Presumption against assuming tanker class" in reason


# ============================================================================
# 5. Presumption of Innocence & Priority Level Tests
# ============================================================================


def test_priority_tier_mapping():
    """Verify score mapping into calibrated priority tiers."""
    # High Priority: >= 75.0
    level, _ = VesselSuspicionScorer.determine_priority_level(total_score=78.5, sar_confidence=0.85)
    assert level == InvestigativePriorityEnum.HIGH_PRIORITY

    # Elevated Priority: 50.0 - 74.9
    level, _ = VesselSuspicionScorer.determine_priority_level(total_score=62.0, sar_confidence=0.85)
    assert level == InvestigativePriorityEnum.ELEVATED_PRIORITY

    # Low Priority: 25.0 - 49.9
    level, _ = VesselSuspicionScorer.determine_priority_level(total_score=35.0, sar_confidence=0.85)
    assert level == InvestigativePriorityEnum.LOW_PRIORITY

    # Unassociated Traffic: < 25.0
    level, _ = VesselSuspicionScorer.determine_priority_level(total_score=15.0, sar_confidence=0.85)
    assert level == InvestigativePriorityEnum.UNASSOCIATED_TRAFFIC


def test_presumption_of_innocence_low_confidence_radar():
    """Verify radar returns with confidence < 0.55 are overridden to INSUFFICIENT_EVIDENCE."""
    # Even if total score would be high (e.g. 80.0), low radar confidence overrides priority
    level, guardrail = VesselSuspicionScorer.determine_priority_level(
        total_score=80.0,
        sar_confidence=0.52,  # < 0.55
    )
    assert level == InvestigativePriorityEnum.INSUFFICIENT_EVIDENCE
    assert guardrail is not None
    assert "EVIDENCE_GUARDRAIL" in guardrail
    assert "presumption of innocence" in guardrail


def test_presumption_of_innocence_unverified_target_override():
    """Verify UNVERIFIED_RADAR_TARGET is always overridden to INSUFFICIENT_EVIDENCE."""
    level, guardrail = VesselSuspicionScorer.determine_priority_level(
        total_score=60.0,
        sar_confidence=0.70,
        classification=VesselClassificationEnum.UNVERIFIED_RADAR_TARGET,
    )
    assert level == InvestigativePriorityEnum.INSUFFICIENT_EVIDENCE


# ============================================================================
# 6. Candidate Ranking & Deterministic Tie-Breaking Tests
# ============================================================================


def test_candidate_ranking_and_tie_breaking():
    """Verify deterministic candidate ranking by score descending, then distance ascending, then vessel_id."""
    scorer = VesselSuspicionScorer()

    # Create 3 vessels
    v_a = make_test_vessel("VESSEL_A", lat=1.251, lon=103.850, confidence=0.85)
    v_b = make_test_vessel("VESSEL_B", lat=1.252, lon=103.850, confidence=0.85)
    v_c = make_test_vessel("VESSEL_C", lat=1.253, lon=103.850, confidence=0.85)

    spill = make_test_spill("SPILL_01", lat=1.250, lon=103.850)

    # Mock correlation result: all 3 are potential dark vessels
    mock_corr = AISCorrelationResult(
        scene_id="TEST_SCENE",
        matches=[],
        dark_vessels=[
            DarkVesselReport(
                sar_detection_id="VESSEL_A",
                detection_location=v_a.location,
                sar_confidence=0.85,
                classification=VesselClassificationEnum.POTENTIAL_DARK_VESSEL,
                coverage_evidence=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
                dark_confirmation_status="UNCONFIRMED",
            ),
            DarkVesselReport(
                sar_detection_id="VESSEL_B",
                detection_location=v_b.location,
                sar_confidence=0.85,
                classification=VesselClassificationEnum.POTENTIAL_DARK_VESSEL,
                coverage_evidence=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
                dark_confirmation_status="UNCONFIRMED",
            ),
            DarkVesselReport(
                sar_detection_id="VESSEL_C",
                detection_location=v_c.location,
                sar_confidence=0.85,
                classification=VesselClassificationEnum.POTENTIAL_DARK_VESSEL,
                coverage_evidence=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
                dark_confirmation_status="UNCONFIRMED",
            ),
        ],
    )

    correlated, ranked = scorer.score_and_rank_candidates(
        sar_detections=[v_c, v_a, v_b],
        correlation_result=mock_corr,
        oil_spills=[spill],
    )

    assert len(ranked) == 3
    # VESSEL_A is closest to spill centroid -> highest proximity score -> ranked first
    assert ranked[0].vessel_id == "VESSEL_A"
    assert ranked[1].vessel_id == "VESSEL_B"
    assert ranked[2].vessel_id == "VESSEL_C"


# ============================================================================
# 7. Canonical VLCC Tanker Scoring Verification
# ============================================================================


def test_canonical_vlcc_tanker_malacca_score():
    """Verify VLCC Tanker in canonical Malacca conditions achieves HIGH_PRIORITY (>= 75.0)."""
    scorer = VesselSuspicionScorer()

    # VLCC Tanker 0.44 km from crude spill, aligned heading 65° vs spill 35.3° (delta = 29.7° <= 30°)
    vessel = make_test_vessel(
        vessel_id="VESSEL_TANKER",
        lat=1.26217,
        lon=103.84680,
        confidence=0.88,
        length_m=289.8,
        heading_deg=65.0,
    )
    spill = make_test_spill(
        spill_id="SPILL_CRUDE",
        lat=1.25860,
        lon=103.84501,
        orientation_deg=35.3,
        is_look_alike=False,
    )
    match = AISCorrelationMatch(
        match_id="MATCH_001",
        sar_detection_id="VESSEL_TANKER",
        mmsi=563001001,
        vessel_name="SYN_MT_OCEAN_PIONEER",
        vessel_type="Tanker",
        distance_m=440.0,
        confidence_score=0.92,
        classification=VesselClassificationEnum.COOPERATIVE_VESSEL,
    )

    breakdown, spill_id, dist_km = scorer.score_candidate(
        vessel=vessel,
        classification=VesselClassificationEnum.COOPERATIVE_VESSEL,
        oil_spills=[spill],
        matched_ais=match,
    )

    assert dist_km is not None
    assert dist_km < 0.5  # Immediate vicinity
    assert breakdown.proximity_score == 40.0
    assert breakdown.alignment_score == 25.0  # Aligned <= 30°
    assert breakdown.transponder_status_score == 0.0  # Cooperative compliant
    assert breakdown.vessel_capability_score == 10.0  # Tanker
    assert breakdown.total_score >= 75.0
    assert breakdown.priority_level == InvestigativePriorityEnum.HIGH_PRIORITY
    assert breakdown.vessel_capability_classification == "TANKER"
    assert breakdown.is_look_alike_dampened is False


def test_remote_cargo_vessel_unassociated_score():
    """Verify remote cargo vessel (> 8 km away) receives UNASSOCIATED_TRAFFIC (< 25.0)."""
    scorer = VesselSuspicionScorer()

    # Vessel is ~15 km away from spill
    vessel = make_test_vessel(
        vessel_id="VESSEL_REMOTE",
        lat=1.38000,
        lon=103.85000,
        confidence=0.85,
        length_m=120.0,
        heading_deg=135.0,  # Transverse heading
    )
    spill = make_test_spill(
        spill_id="SPILL_01",
        lat=1.25000,
        lon=103.85000,
        orientation_deg=45.0,
    )
    match = AISCorrelationMatch(
        match_id="MATCH_REMOTE",
        sar_detection_id="VESSEL_REMOTE",
        mmsi=563099999,
        vessel_name="SYN_MV_BYSTANDER",
        vessel_type="Cargo",
        distance_m=10.0,
        confidence_score=0.95,
        classification=VesselClassificationEnum.COOPERATIVE_VESSEL,
    )

    breakdown, _, dist_km = scorer.score_candidate(
        vessel=vessel,
        classification=VesselClassificationEnum.COOPERATIVE_VESSEL,
        oil_spills=[spill],
        matched_ais=match,
    )

    assert dist_km is not None and dist_km > 8.0
    assert breakdown.proximity_score == 0.0
    assert breakdown.transponder_status_score == 0.0  # Cooperative compliant
    assert breakdown.total_score < 25.0
    assert breakdown.priority_level == InvestigativePriorityEnum.UNASSOCIATED_TRAFFIC
