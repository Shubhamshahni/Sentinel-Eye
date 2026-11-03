"""Unit tests for Spatial-Kinematic Association & Dark Vessel Identification (Plan 04-02).

Validates:
1. Spatial association using Haversine distances with dynamic uncertainty gating.
2. Bipartite 1-to-1 assignment avoiding multiple associations for a single AIS track.
3. 180° radar heading ambiguity resolution.
4. Static dimension compatibility verification.
5. Calibrated 5-tier classification hierarchy:
   - COOPERATIVE_VESSEL
   - POTENTIAL_DARK_VESSEL
   - SUSPECTED_DARK_VESSEL
   - UNVERIFIED_RADAR_TARGET
   - UNMATCHED_AIS_GHOST
6. Evidence standards: absence of AIS does not prove deliberate shutdown;
   SUSPECTED_DARK_VESSEL requires verified adequate receiver coverage.
7. Unverified radar targets (conf < 0.50) protected from dark vessel accusations.
8. Unmatched AIS ghosts flagged inside scene extent.
9. Temporal mismatch defense preservation.
10. Ground truth independence and synthetic provenance preservation.
11. End-to-end validation on canonical Malacca and Coastal Patrol scenarios.
12. Processing latency benchmark (< 15ms for 20 SAR vs 50 AIS).
"""

from datetime import datetime, timezone
from pathlib import Path
import time
import pytest

from core.ais.correlator import AISCorrelator, compute_heading_ambiguity_delta
from core.ais.interpolator import AISTrackInterpolator
from core.ais.synthetic import SyntheticAISFixtureGenerator
from core.contracts.ais_contract import (
    InterpolatedAISPosition,
    InterpolationMethodEnum,
    TemporalMismatchReport,
    TemporalMismatchStatusEnum,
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
from core.contracts.detection_contract import VesselDetection
from core.contracts.types import BoundingBox, GeoPoint
from core.detection.pipeline import SARDetectorPipeline
from core.errors import TemporalMismatchError
from core.sar.ard import AnalysisReadySARScene


# ============================================================================
# Helpers & Fixtures
# ============================================================================


def make_sar_detection(
    detection_id: str,
    lat: float,
    lon: float,
    confidence: float = 0.85,
    heading_deg: float = 45.0,
    length_m: float = 120.0,
    rcs_contrast_db: float = 15.0,
    is_synthetic: bool = True,
) -> VesselDetection:
    """Helper creating a test SAR VesselDetection."""
    return VesselDetection(
        detection_id=detection_id,
        confidence=confidence,
        bbox=(100.0, 100.0, 120.0, 120.0),
        location=GeoPoint(lat=lat, lon=lon),
        estimated_length_m=length_m,
        estimated_heading_deg=heading_deg,
        rcs_contrast_db=rcs_contrast_db,
        is_simulated_ground_truth=is_synthetic,
    )


def make_interpolated_ais(
    mmsi: int,
    lat: float,
    lon: float,
    cog: float = 45.0,
    heading: float = 45.0,
    length_m: float = 120.0,
    uncertainty_m: float = 15.0,
    is_synthetic: bool = True,
    is_extrapolated: bool = False,
) -> InterpolatedAISPosition:
    """Helper creating a test InterpolatedAISPosition."""
    return InterpolatedAISPosition(
        mmsi=mmsi,
        vessel_name=f"VESSEL_{mmsi}",
        vessel_type="Cargo",
        target_time=datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc),
        latitude=lat,
        longitude=lon,
        sog=12.0,
        cog=cog,
        heading=heading,
        length_m=length_m,
        method=(
            InterpolationMethodEnum.DEAD_RECKONING_EXTRAPOLATION
            if is_extrapolated
            else InterpolationMethodEnum.SPHERICAL_INTERPOLATION
        ),
        time_offset_seconds=10.0,
        estimated_uncertainty_radius_m=uncertainty_m,
        is_extrapolated=is_extrapolated,
        is_synthetic=is_synthetic,
    )


# ============================================================================
# 1. Heading Ambiguity & Delta Unit Tests
# ============================================================================


def test_heading_ambiguity_direct_alignment():
    """Verify angular difference when SAR heading and AIS COG directly align."""
    delta, flipped = compute_heading_ambiguity_delta(sar_heading_deg=65.0, ais_heading_deg=65.0)
    assert delta == pytest.approx(0.0, abs=1e-3)
    assert flipped is False

    delta, flipped = compute_heading_ambiguity_delta(sar_heading_deg=65.0, ais_heading_deg=70.0)
    assert delta == pytest.approx(5.0, abs=1e-3)
    assert flipped is False


def test_heading_ambiguity_180_deg_flip_resolution():
    """Verify 180° ambiguity resolution when SAR heading is reciprocal to AIS COG."""
    # 65° SAR vs 245° AIS (245 - 65 = 180 -> reciprocal heading)
    delta, flipped = compute_heading_ambiguity_delta(sar_heading_deg=65.0, ais_heading_deg=245.0)
    assert delta == pytest.approx(0.0, abs=1e-3)
    assert flipped is True

    # 10° SAR vs 192° AIS (192 - (10+180) = 2° delta with flip)
    delta, flipped = compute_heading_ambiguity_delta(sar_heading_deg=10.0, ais_heading_deg=192.0)
    assert delta == pytest.approx(2.0, abs=1e-3)
    assert flipped is True


def test_heading_ambiguity_boundary_wrapping():
    """Verify angular calculation across 0/360 boundary."""
    # 5° SAR vs 355° AIS (direct delta = 10°)
    delta, flipped = compute_heading_ambiguity_delta(sar_heading_deg=5.0, ais_heading_deg=355.0)
    assert delta == pytest.approx(10.0, abs=1e-3)
    assert flipped is False

    # 5° SAR vs 184° AIS ((5+180) = 185 vs 184 -> 1° delta with flip)
    delta, flipped = compute_heading_ambiguity_delta(sar_heading_deg=5.0, ais_heading_deg=184.0)
    assert delta == pytest.approx(1.0, abs=1e-3)
    assert flipped is True


# ============================================================================
# 2. Spatial Association & Bipartite Assignment Tests
# ============================================================================


def test_cooperative_vessel_matching():
    """Verify standard spatial association matches close SAR detection and AIS position."""
    sar = [make_sar_detection("DET_01", lat=1.2500, lon=103.8500, heading_deg=90.0, length_m=100.0)]
    ais = [make_interpolated_ais(563001001, lat=1.2502, lon=103.8502, cog=90.0, length_m=105.0)]

    correlator = AISCorrelator(max_association_distance_m=1200.0)
    result = correlator.correlate(sar_detections=sar, interpolated_ais=ais, scene_id="TEST_SCENE")

    assert result.cooperative_count == 1
    assert len(result.matches) == 1
    assert len(result.dark_vessels) == 0

    match = result.matches[0]
    assert match.sar_detection_id == "DET_01"
    assert match.mmsi == 563001001
    assert match.distance_m < 50.0
    assert match.is_kinematically_consistent is True
    assert match.classification == VesselClassificationEnum.COOPERATIVE_VESSEL
    assert match.confidence_score > 0.80
    assert any("SPATIAL_GATE_MET" in flag for flag in match.explainability_flags)
    assert any("KINEMATIC_HEADING_ALIGNED" in flag for flag in match.explainability_flags)
    assert any("DIMENSION_COMPATIBLE" in flag for flag in match.explainability_flags)


def test_one_to_one_bipartite_assignment():
    """Verify bipartite assignment enforces strict 1-to-1 matching (no duplicate assignments)."""
    # 2 SAR detections close to 1 AIS vessel
    sar1 = make_sar_detection("DET_CLOSE", lat=1.2500, lon=103.8500)
    sar2 = make_sar_detection("DET_FARTHER", lat=1.2505, lon=103.8505)
    ais = [make_interpolated_ais(563001001, lat=1.2501, lon=103.8501)]

    correlator = AISCorrelator()
    result = correlator.correlate(sar_detections=[sar1, sar2], interpolated_ais=ais)

    # Exactly 1 match allowed; DET_CLOSE should get the AIS target
    assert result.cooperative_count == 1
    assert len(result.matches) == 1
    assert result.matches[0].sar_detection_id == "DET_CLOSE"
    assert result.matches[0].mmsi == 563001001

    # DET_FARTHER must NOT share the AIS target; becomes unassociated dark vessel
    assert len(result.dark_vessels) == 1
    assert result.dark_vessels[0].sar_detection_id == "DET_FARTHER"
    assert result.dark_vessels[0].nearest_ais_mmsi == 563001001


def test_distance_gate_rejection():
    """Verify targets separated by more than search gate are not matched."""
    # Separation is ~3.3 km (greater than default 1200m gate)
    sar = [make_sar_detection("DET_FAR", lat=1.2500, lon=103.8500)]
    ais = [make_interpolated_ais(563001001, lat=1.2800, lon=103.8500)]

    correlator = AISCorrelator(max_association_distance_m=1200.0)
    result = correlator.correlate(sar_detections=sar, interpolated_ais=ais)

    assert result.cooperative_count == 0
    assert len(result.matches) == 0
    assert len(result.dark_vessels) == 1
    assert result.dark_vessels[0].sar_detection_id == "DET_FAR"
    assert result.dark_vessels[0].distance_to_nearest_ais_m > 3000.0


def test_dynamic_uncertainty_gating():
    """Verify dynamic uncertainty expands the gating threshold for dead-reckoning extrapolation."""
    # Distance between targets is ~1350m
    # At lat 1.25, 0.0121 deg lat ≈ 1347m
    sar = [make_sar_detection("DET_DR", lat=1.2500, lon=103.8500)]

    # Case A: Low uncertainty (10m) -> Gate = 1200 + 10 = 1210m -> Rejection
    ais_tight = [make_interpolated_ais(563001001, lat=1.2621, lon=103.8500, uncertainty_m=10.0)]
    correlator = AISCorrelator(max_association_distance_m=1200.0)
    res_tight = correlator.correlate(sar_detections=sar, interpolated_ais=ais_tight)
    assert res_tight.cooperative_count == 0

    # Case B: High uncertainty (200m, dead reckoning) -> Gate = 1200 + 200 = 1400m -> Match Accepted
    ais_expanded = [
        make_interpolated_ais(563001001, lat=1.2621, lon=103.8500, uncertainty_m=200.0, is_extrapolated=True)
    ]
    res_expanded = correlator.correlate(sar_detections=sar, interpolated_ais=ais_expanded)
    assert res_expanded.cooperative_count == 1
    assert any("DEAD_RECKONING_EXTRAPOLATION" in f for f in res_expanded.matches[0].explainability_flags)


def test_scipy_hungarian_optimal_assignment_vs_greedy():
    """Verify optimal Kuhn-Munkres Hungarian assignment minimizes global distance.

    Differentiates true SciPy linear_sum_assignment from a greedy nearest-neighbor heuristic:
    - SAR 1 is close to AIS A (10m) and AIS B (15m).
    - SAR 2 is close to AIS A (12m), but farther from AIS B (~30m).
    - Greedy chooses (SAR 1 -> AIS A @ 10m), forcing (SAR 2 -> AIS B @ 30m) => total cost = 40m.
    - Optimal Hungarian assigns (SAR 1 -> AIS B @ 15m) and (SAR 2 -> AIS A @ 12m) => total cost = 27m.
    """
    deg_per_m = 1.0 / 111320.0

    # SAR 1 at origin
    sar1 = make_sar_detection("SAR_01", lat=1.250000, lon=103.850000)

    # AIS A at +10m North of SAR 1
    ais_a = make_interpolated_ais(563000001, lat=1.250000 + 10.0 * deg_per_m, lon=103.850000)

    # AIS B at +15m East of SAR 1
    ais_b = make_interpolated_ais(563000002, lat=1.250000, lon=103.850000 + 15.0 * deg_per_m)

    # SAR 2 at +10m North, -12m West of origin (exactly 12m West of AIS A)
    sar2 = make_sar_detection(
        "SAR_02",
        lat=1.250000 + 10.0 * deg_per_m,
        lon=103.850000 - 12.0 * deg_per_m,
    )

    correlator = AISCorrelator(max_association_distance_m=1200.0)
    result = correlator.correlate(sar_detections=[sar1, sar2], interpolated_ais=[ais_a, ais_b])

    assert result.cooperative_count == 2
    m1 = result.get_match_by_sar_id("SAR_01")
    m2 = result.get_match_by_sar_id("SAR_02")
    assert m1 is not None
    assert m2 is not None

    # Hungarian optimal assignment: SAR_01 -> AIS_B (563000002) and SAR_02 -> AIS_A (563000001)
    assert m1.mmsi == 563000002
    assert m2.mmsi == 563000001
    assert (m1.distance_m + m2.distance_m) < 30.0


# ============================================================================
# 3. Dimension Compatibility Tests
# ============================================================================


def test_dimension_compatibility_evaluation():
    """Verify dimension match ratio calculation and explainability flags."""
    # Lengths match closely (100m vs 105m -> ratio 0.95)
    sar1 = make_sar_detection("DET_COMPAT", lat=1.2500, lon=103.8500, length_m=100.0)
    ais1 = make_interpolated_ais(563001001, lat=1.2501, lon=103.8501, length_m=105.0)

    # Lengths diverge severely (250m vs 50m -> ratio 5.0)
    sar2 = make_sar_detection("DET_DIVERG", lat=1.3500, lon=103.8500, length_m=250.0)
    ais2 = make_interpolated_ais(563002002, lat=1.3501, lon=103.8501, length_m=50.0)

    correlator = AISCorrelator(length_tolerance_ratio=0.50)
    res = correlator.correlate(sar_detections=[sar1, sar2], interpolated_ais=[ais1, ais2])

    m1 = res.get_match_by_sar_id("DET_COMPAT")
    assert m1 is not None
    assert m1.dimension_match_ratio == 0.95
    assert any("DIMENSION_COMPATIBLE" in f for f in m1.explainability_flags)

    m2 = res.get_match_by_sar_id("DET_DIVERG")
    assert m2 is not None
    assert m2.dimension_match_ratio == 5.0
    assert any("DIMENSION_DISCREPANT" in f for f in m2.explainability_flags)


# ============================================================================
# 4. Calibrated Classification Hierarchy & Evidence Safeguards
# ============================================================================


def test_unverified_radar_target_low_confidence():
    """Verify low-confidence radar detection is classified as UNVERIFIED_RADAR_TARGET.

    Scientific Safeguard: Prevents falsely accusing sea clutter of being a dark vessel.
    """
    sar = [make_sar_detection("DET_CLUTTER", lat=1.2500, lon=103.8500, confidence=0.42)]
    correlator = AISCorrelator(low_confidence_sar_threshold=0.50)
    result = correlator.correlate(sar_detections=sar, interpolated_ais=[])

    assert result.unverified_target_count == 1
    assert result.potential_dark_count == 0
    assert result.suspected_dark_count == 0

    report = result.dark_vessels[0]
    assert report.classification == VesselClassificationEnum.UNVERIFIED_RADAR_TARGET
    assert "UNVERIFIED" in report.dark_confirmation_status
    assert "below verification threshold" in report.dark_confirmation_status


def test_default_classification_potential_dark_when_coverage_unavailable():
    """Verify strong radar target remains POTENTIAL_DARK_VESSEL when coverage data is unavailable.

    Scientific Safeguard: Only permit confirmed/suspected dark vessel if independent coverage supports it.
    """
    sar = [
        make_sar_detection(
            "DET_DARK_STRONG",
            lat=1.2500,
            lon=103.8500,
            confidence=0.88,
            length_m=120.0,
            rcs_contrast_db=22.0,
        )
    ]
    correlator = AISCorrelator()
    result = correlator.correlate(
        sar_detections=sar,
        interpolated_ais=[],
        coverage_status=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
    )

    assert result.potential_dark_count == 1
    assert result.suspected_dark_count == 0

    report = result.dark_vessels[0]
    assert report.classification == VesselClassificationEnum.POTENTIAL_DARK_VESSEL
    assert report.coverage_evidence == CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE
    assert (
        report.dark_confirmation_status
        == "Dark-vessel status cannot be confirmed: independent AIS receiver coverage information is unavailable."
    )
    assert any("Dark-vessel status cannot be confirmed" in r for r in report.classification_reasons)


def test_unknown_carriage_applicability_retains_potential_dark():
    """Verify unassociated radar target with unknown carriage status remains POTENTIAL_DARK_VESSEL.

    Scientific Safeguard: Tonnage, passenger status, and flag jurisdiction cannot be inferred from
    radar imagery alone. Target must NOT be accused of being a suspected dark vessel on an unverified
    legal assumption.
    """
    sar = [
        make_sar_detection(
            "DET_LARGE_UNKNOWN",
            lat=1.2500,
            lon=103.8500,
            confidence=0.92,
            length_m=150.0,
            rcs_contrast_db=25.0,
        )
    ]
    correlator = AISCorrelator()
    result = correlator.correlate(
        sar_detections=sar,
        interpolated_ais=[],
        coverage_status=CoverageEvidenceStatusEnum.VERIFIED_ADEQUATE,
        # Default vessel_carriage_requirements is None -> UNDETERMINED
    )

    assert result.potential_dark_count == 1
    assert result.suspected_dark_count == 0

    report = result.dark_vessels[0]
    assert report.classification == VesselClassificationEnum.POTENTIAL_DARK_VESSEL
    assert report.carriage_requirement == AISCarriageRequirementStatusEnum.UNDETERMINED
    assert "POTENTIAL_NON_REPORTING" in report.dark_confirmation_status
    assert "undetermined" in report.dark_confirmation_status
    assert any("Statutory AIS carriage requirement is UNDETERMINED" in r for r in report.classification_reasons)


def test_rcs_alone_cannot_establish_legal_carriage():
    """Verify that elevated RCS contrast alone cannot establish mandatory legal carriage.

    Scientific Safeguard: RCS contrast reflects physical structural radar backscatter (e.g. corner
    reflectors, metallic bulkheads) and does NOT establish statutory carriage obligations under SOLAS.
    """
    sar = [
        make_sar_detection(
            "DET_HIGH_RCS",
            lat=1.2500,
            lon=103.8500,
            confidence=0.95,
            length_m=18.0,
            rcs_contrast_db=32.0,  # Extremely high RCS contrast
        )
    ]
    correlator = AISCorrelator()
    result = correlator.correlate(
        sar_detections=sar,
        interpolated_ais=[],
        coverage_status=CoverageEvidenceStatusEnum.VERIFIED_ADEQUATE,
    )

    # Must NOT elevate to suspected dark based on RCS alone
    assert result.potential_dark_count == 1
    assert result.suspected_dark_count == 0

    report = result.dark_vessels[0]
    assert report.classification == VesselClassificationEnum.POTENTIAL_DARK_VESSEL
    assert report.carriage_requirement == AISCarriageRequirementStatusEnum.UNDETERMINED
    assert any("RCS contrast and radar dimensions reflect physical scattering" in r for r in report.classification_reasons)


def test_elevation_to_suspected_dark_with_verified_coverage_and_mandatory_carriage():
    """Verify elevation to SUSPECTED_DARK_VESSEL occurs when coverage is verified AND carriage is mandatory."""
    sar = [
        make_sar_detection(
            "DET_SOLAS_VESSEL",
            lat=1.2500,
            lon=103.8500,
            confidence=0.92,
            length_m=150.0,
            rcs_contrast_db=25.0,
        )
    ]
    correlator = AISCorrelator()
    result = correlator.correlate(
        sar_detections=sar,
        interpolated_ais=[],
        coverage_status=CoverageEvidenceStatusEnum.VERIFIED_ADEQUATE,
        vessel_carriage_requirements={"DET_SOLAS_VESSEL": AISCarriageRequirementStatusEnum.MANDATORY},
    )

    assert result.suspected_dark_count == 1
    assert result.potential_dark_count == 0

    report = result.dark_vessels[0]
    assert report.classification == VesselClassificationEnum.SUSPECTED_DARK_VESSEL
    assert report.carriage_requirement == AISCarriageRequirementStatusEnum.MANDATORY
    assert report.coverage_evidence == CoverageEvidenceStatusEnum.VERIFIED_ADEQUATE
    assert "CONFIRMED_NON_REPORTING" in report.dark_confirmation_status
    assert any("confirmed mandatory statutory AIS carriage" in r for r in report.classification_reasons)


def test_verified_coverage_exempt_craft_remains_potential():
    """Verify craft confirmed exempt from carriage remains POTENTIAL_DARK_VESSEL even with verified coverage.

    Scientific Safeguard: Vessels with confirmed statutory exemption are not violating regulations.
    """
    sar = [
        make_sar_detection(
            "DET_EXEMPT_VESSEL",
            lat=1.2500,
            lon=103.8500,
            confidence=0.85,
            length_m=15.0,
            rcs_contrast_db=8.0,
        )
    ]
    correlator = AISCorrelator()
    result = correlator.correlate(
        sar_detections=sar,
        interpolated_ais=[],
        coverage_status=CoverageEvidenceStatusEnum.VERIFIED_ADEQUATE,
        vessel_carriage_requirements={"DET_EXEMPT_VESSEL": AISCarriageRequirementStatusEnum.EXEMPT},
    )

    assert result.potential_dark_count == 1
    assert result.suspected_dark_count == 0
    report = result.dark_vessels[0]
    assert report.classification == VesselClassificationEnum.POTENTIAL_DARK_VESSEL
    assert report.carriage_requirement == AISCarriageRequirementStatusEnum.EXEMPT
    assert "EXEMPT_NON_REPORTING" in report.dark_confirmation_status
    assert any("confirmed statutory exemption from AIS carriage" in r for r in report.classification_reasons)


def test_known_dead_zone_retains_potential_dark():
    """Verify targets in known dead zones retain POTENTIAL_DARK_VESSEL with VHF shadow explanation."""
    sar = [make_sar_detection("DET_DEADZONE", lat=1.2500, lon=103.8500, confidence=0.85, length_m=80.0)]
    correlator = AISCorrelator()
    result = correlator.correlate(
        sar_detections=sar,
        interpolated_ais=[],
        coverage_status=CoverageEvidenceStatusEnum.KNOWN_DEAD_ZONE,
    )

    assert result.potential_dark_count == 1
    report = result.dark_vessels[0]
    assert report.classification == VesselClassificationEnum.POTENTIAL_DARK_VESSEL
    assert "UNCONFIRMED" in report.dark_confirmation_status
    assert any("known VHF receiver shadow" in r for r in report.classification_reasons)


# ============================================================================
# 5. Unmatched AIS Target Identification (Ghosts)
# ============================================================================


def test_unmatched_ais_target_identification():
    """Verify AIS transponders located within scene extent lacking radar detections are flagged as ghosts."""
    scene_bbox = BoundingBox(min_lat=1.20, min_lon=103.80, max_lat=1.30, max_lon=103.90)

    # AIS 1: Inside scene bbox, unmatched -> UNMATCHED_AIS_GHOST
    ais_inside = make_interpolated_ais(563001001, lat=1.2500, lon=103.8500)

    # AIS 2: Well outside scene bbox -> Excluded from ghosts
    ais_outside = make_interpolated_ais(563099999, lat=1.4500, lon=104.0500)

    correlator = AISCorrelator()
    result = correlator.correlate(
        sar_detections=[],
        interpolated_ais=[ais_inside, ais_outside],
        scene_bbox=scene_bbox,
    )

    assert result.unmatched_ais_count == 1
    assert len(result.unmatched_ais) == 1

    ghost = result.unmatched_ais[0]
    assert ghost.mmsi == 563001001
    assert ghost.classification == VesselClassificationEnum.UNMATCHED_AIS_GHOST
    assert len(ghost.possible_causes) >= 3
    assert any("below radar resolution" in c for c in ghost.possible_causes)


# ============================================================================
# 6. Temporal Mismatch Gate Defense
# ============================================================================


def test_temporal_mismatch_gate_blocks_correlation():
    """Verify correlation is strictly refused when temporal mismatch report forbids attribution."""
    mismatch_report = TemporalMismatchReport(
        status=TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW,
        sar_scene_id="SCENE_01",
        sar_acquisition_time=datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc),
        temporal_gap_days=614.5,
        attribution_permitted=False,
        message="TEMPORAL MISMATCH DETECTED: AIS window is disjoint by 614.5 days.",
    )

    correlator = AISCorrelator(enforce_temporal_mismatch_gate=True)
    with pytest.raises(TemporalMismatchError) as exc_info:
        correlator.correlate(
            sar_detections=[make_sar_detection("DET_01", 1.25, 103.85)],
            interpolated_ais=[make_interpolated_ais(563001001, 1.25, 103.85)],
            mismatch_report=mismatch_report,
        )
    assert "TEMPORAL MISMATCH DETECTED" in str(exc_info.value)

    # Without exception enforcement, returns attribution_permitted=False container
    correlator_lenient = AISCorrelator(enforce_temporal_mismatch_gate=False)
    res = correlator_lenient.correlate(
        sar_detections=[make_sar_detection("DET_01", 1.25, 103.85)],
        interpolated_ais=[make_interpolated_ais(563001001, 1.25, 103.85)],
        mismatch_report=mismatch_report,
    )
    assert res.attribution_permitted is False
    assert len(res.matches) == 0


# ============================================================================
# 7. Ground Truth Independence & Synthetic Provenance
# ============================================================================


def test_ground_truth_independence_and_synthetic_provenance():
    """Verify correlator operates purely on algorithmic detection inputs without GT dependencies."""
    sar = [make_sar_detection("DET_SYN", 1.25, 103.85, is_synthetic=True)]
    ais = [make_interpolated_ais(563001001, 1.25, 103.85, is_synthetic=True)]

    correlator = AISCorrelator()
    result = correlator.correlate(sar_detections=sar, interpolated_ais=ais)

    assert result.is_synthetic is True
    assert result.matches[0].is_synthetic is True


# ============================================================================
# 8. Canonical Scenario Validations (Malacca & Coastal Patrol)
# ============================================================================


@pytest.fixture(scope="module")
def malacca_scene() -> AnalysisReadySARScene:
    """Load canonical Strait of Malacca scene."""
    scene_path = Path("data/sample/sar/strait_of_malacca_spill")
    if not scene_path.exists():
        pytest.skip("Malacca ARD fixture not materialized")
    return AnalysisReadySARScene.load(scene_path)


@pytest.fixture(scope="module")
def coastal_scene() -> AnalysisReadySARScene:
    """Load canonical Coastal Patrol scene."""
    scene_path = Path("data/sample/sar/coastal_patrol")
    if not scene_path.exists():
        pytest.skip("Coastal Patrol ARD fixture not materialized")
    return AnalysisReadySARScene.load(scene_path)


def test_canonical_malacca_scenario_correlation(malacca_scene: AnalysisReadySARScene):
    """Verify correlation on canonical Strait of Malacca scenario.

    Acceptance Criteria:
    - 5 cooperative commercial vessels correctly matched (F1 = 1.00 on cooperative fleet).
    - Heading ambiguity check verifies 65° SAR heading matches 245° AIS COG.
    - 1 non-reporting dark vessel (skiff at row 100, col 100) correctly identified.
    - Bystander vessel outside scene extent correctly excluded from ghosts.
    """
    # 1. Run SAR feature detection pipeline (algorithmic detector, not ground truth!)
    pipeline = SARDetectorPipeline()
    sar_detections = pipeline.detect(malacca_scene)
    assert sar_detections.total_vessels == 6

    # 2. Generate independent AIS scenario tracks with continuous reporting for commercial vessels
    t_sar = malacca_scene.acquisition_time
    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="strait_of_malacca_spill",
        base_time=t_sar,
        duration_minutes=60.0,
        include_silent_gap=False,  # Evaluates 5 cooperative commercial vessels
    )

    # 3. Interpolate AIS tracks to exact T_SAR
    interpolated_ais = AISTrackInterpolator.interpolate_tracks_batch(tracks=tracks, target_time=t_sar)
    assert len(interpolated_ais) == 6

    # 4. Correlate
    correlator = AISCorrelator(max_association_distance_m=1200.0)
    result = correlator.correlate(
        sar_detections=sar_detections.vessels,
        interpolated_ais=interpolated_ais,
        scene_bbox=malacca_scene.bbox,
        scene_id=malacca_scene.scene_id,
        coverage_status=CoverageEvidenceStatusEnum.COVERAGE_UNAVAILABLE,
    )

    # Verify 5 cooperative commercial vessels matched
    assert result.cooperative_count == 5
    assert len(result.matches) == 5

    # Verify reciprocal heading alignment (65° vs 245°)
    mmsi_star_match = result.get_match_by_mmsi(563002002)
    assert mmsi_star_match is not None
    assert mmsi_star_match.is_kinematically_consistent is True

    # Verify the 1 non-reporting dark vessel (radar craft at row 100, col 100)
    assert len(result.dark_vessels) == 1
    dark_vessel = result.dark_vessels[0]
    assert dark_vessel.classification == VesselClassificationEnum.POTENTIAL_DARK_VESSEL
    assert (
        dark_vessel.dark_confirmation_status
        == "Dark-vessel status cannot be confirmed: independent AIS receiver coverage information is unavailable."
    )

    # Verify bystander outside scene extent is excluded from ghost list
    bystander_ghosts = [g for g in result.unmatched_ais if g.mmsi == 563099999]
    assert len(bystander_ghosts) == 0


def test_canonical_coastal_patrol_scenario_correlation(coastal_scene: AnalysisReadySARScene):
    """Verify correlation on canonical Coastal Patrol scenario."""
    pipeline = SARDetectorPipeline()
    sar_detections = pipeline.detect(coastal_scene)

    t_sar = coastal_scene.acquisition_time
    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="coastal_patrol",
        base_time=t_sar,
    )
    interpolated_ais = AISTrackInterpolator.interpolate_tracks_batch(tracks=tracks, target_time=t_sar)

    correlator = AISCorrelator()
    result = correlator.correlate(
        sar_detections=sar_detections.vessels,
        interpolated_ais=interpolated_ais,
        scene_bbox=coastal_scene.bbox,
        scene_id=coastal_scene.scene_id,
        coverage_status=CoverageEvidenceStatusEnum.VERIFIED_ADEQUATE,
    )

    assert result.total_sar_detections == sar_detections.total_vessels
    assert result.cooperative_count >= 2
    # Verify dark candidate identification under verified adequate coverage
    assert result.suspected_dark_count + result.potential_dark_count >= 1


# ============================================================================
# 9. Performance & NFR-1 Latency Benchmark
# ============================================================================


def test_correlation_performance_latency():
    """Verify matching 20 SAR detections against 50 AIS tracks executes in < 15ms on CPU (NFR-1)."""
    # Synthesize 20 SAR detections
    sar_dets = [
        make_sar_detection(f"DET_{i:02d}", lat=1.20 + (i * 0.005), lon=103.80 + (i * 0.005))
        for i in range(20)
    ]

    # Synthesize 50 AIS tracks
    ais_pos = [
        make_interpolated_ais(563000000 + j, lat=1.20 + (j * 0.003), lon=103.80 + (j * 0.003))
        for j in range(50)
    ]

    correlator = AISCorrelator()

    # Warmup
    correlator.correlate(sar_detections=sar_dets, interpolated_ais=ais_pos)

    # Measure best of 3 runs to avoid OS thread scheduling / GC jitter on Windows
    latencies = []
    for _ in range(3):
        t0 = time.perf_counter()
        result = correlator.correlate(sar_detections=sar_dets, interpolated_ais=ais_pos)
        latencies.append((time.perf_counter() - t0) * 1000.0)

    best_latency_ms = min(latencies)
    assert best_latency_ms < 15.0, f"Correlation latency {best_latency_ms:.2f}ms exceeded 15ms target"
    assert result.total_sar_detections == 20
    assert result.total_ais_positions == 50


# ============================================================================
# 10. GeoJSON Output & Contract Completeness
# ============================================================================


def test_geojson_feature_collection_export():
    """Verify to_geojson_feature_collection outputs compliant RFC 7946 features."""
    sar = [
        make_sar_detection("DET_01", lat=1.2500, lon=103.8500),
        make_sar_detection("DET_02", lat=1.2600, lon=103.8600),
    ]
    ais = [
        make_interpolated_ais(563001001, lat=1.2501, lon=103.8501),
        make_interpolated_ais(563002002, lat=1.2700, lon=103.8700),  # inside bbox, unmatched ghost
    ]
    bbox = BoundingBox(min_lat=1.20, min_lon=103.80, max_lat=1.30, max_lon=103.90)

    correlator = AISCorrelator()
    result = correlator.correlate(
        sar_detections=sar,
        interpolated_ais=ais,
        scene_bbox=bbox,
        scene_id="GEOJSON_TEST",
    )

    geojson = result.to_geojson_feature_collection()
    assert geojson["type"] == "FeatureCollection"
    assert "features" in geojson
    assert len(geojson["features"]) == 3  # 1 match + 1 dark vessel + 1 unmatched ghost

    feature_types = {f["properties"]["feature_type"] for f in geojson["features"]}
    assert "correlation_match" in feature_types
    assert "dark_vessel_candidate" in feature_types
    assert "unmatched_ais_target" in feature_types
