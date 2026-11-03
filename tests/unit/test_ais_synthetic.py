"""Unit tests for SyntheticAISFixtureGenerator and synthetic provenance."""

from datetime import datetime, timezone
import pytest

from core.ais.interpolator import AISTrackInterpolator
from core.ais.synthetic import SyntheticAISFixtureGenerator


def test_malacca_scenario_fixture_generation():
    """Verify independent generation of Malacca scenario AIS fixtures."""
    t_sar = datetime(2026, 11, 3, 17, 32, 27, tzinfo=timezone.utc)
    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="strait_of_malacca_spill",
        base_time=t_sar,
        duration_minutes=60.0,
        sample_interval_seconds=180.0,
    )

    assert len(tracks) >= 5

    # Check synthetic provenance tags
    for mmsi, trk in tracks.items():
        assert len(trk.records) > 0
        for r in trk.records:
            assert r.is_synthetic is True
            assert r.callsign.startswith("SYN_")
            assert 100000000 <= r.mmsi <= 999999999

    # 1. Cooperative Tanker Check (MT Ocean Pioneer)
    assert 563001001 in tracks
    tanker_pos = AISTrackInterpolator.interpolate_track(tracks[563001001], t_sar)
    assert tanker_pos is not None
    assert tanker_pos.is_extrapolated is False
    assert tanker_pos.vessel_type == "Tanker"
    assert tanker_pos.is_synthetic is True

    # 2. Missing-Record Vessel Check (OSV Southern Seas stopped 25 min prior)
    assert 563005005 in tracks
    osv_track = tracks[563005005]
    assert osv_track.end_time < t_sar
    # Because gap is 25 minutes (> 15 minutes max extrapolation limit), dead reckoning must be refused
    osv_pos = AISTrackInterpolator.interpolate_track(osv_track, t_sar)
    assert osv_pos is None

    # 3. Unmatched AIS Vessel Check (Bystander outside scene extent)
    assert 563099999 in tracks
    bystander_pos = AISTrackInterpolator.interpolate_track(tracks[563099999], t_sar)
    assert bystander_pos is not None
    # Position is well to the Northeast of Malacca center (lat ~ 1.295 > 1.275)
    assert bystander_pos.latitude > 1.28


def test_coastal_patrol_scenario_fixture_generation():
    """Verify independent generation of Coastal Patrol scenario AIS fixtures."""
    t_sar = datetime(2026, 11, 3, 17, 32, 27, tzinfo=timezone.utc)
    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="coastal_patrol",
        base_time=t_sar,
        duration_minutes=60.0,
    )

    assert len(tracks) >= 4

    for mmsi, trk in tracks.items():
        for r in trk.records:
            assert r.is_synthetic is True

    # Coastal cargo
    assert 235001001 in tracks
    # Patrol vessel
    assert 235003003 in tracks
    # Ferry
    assert 235004004 in tracks
    # Unmatched offshore vessel
    assert 235099999 in tracks

    patrol_pos = AISTrackInterpolator.interpolate_track(tracks[235003003], t_sar)
    assert patrol_pos is not None
    assert patrol_pos.vessel_type == "Law Enforcement"


def test_unknown_scenario_rejection():
    """Verify invalid scenario names raise ValueError."""
    t_sar = datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        SyntheticAISFixtureGenerator.generate_scenario_tracks(
            scenario_name="nonexistent_scenario",
            base_time=t_sar,
        )
