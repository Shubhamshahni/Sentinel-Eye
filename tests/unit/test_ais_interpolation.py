"""Unit tests for AISTrackInterpolator and dynamic uncertainty estimation."""

from datetime import datetime, timedelta, timezone
import pytest

from core.ais.interpolator import (
    AISTrackInterpolator,
    angular_shortest_difference,
    interpolate_angle,
)
from core.contracts.ais_contract import (
    AISRecord,
    AISTrack,
    InterpolationMethodEnum,
)


def test_angular_shortest_difference():
    """Verify angular shortest difference calculations across 0/360 boundary."""
    # Within standard quadrant
    assert angular_shortest_difference(45.0, 65.0) == 20.0
    assert angular_shortest_difference(65.0, 45.0) == -20.0

    # Crossing 0/360 boundary: 355° to 5° is +10°
    assert angular_shortest_difference(355.0, 5.0) == 10.0
    # Crossing 0/360 boundary: 5° to 355° is -10°
    assert angular_shortest_difference(5.0, 355.0) == -10.0

    # Opposite directions
    assert abs(abs(angular_shortest_difference(0.0, 180.0)) - 180.0) < 1e-4


def test_interpolate_angle_wrapping():
    """Verify angular interpolation properly wraps around 0/360 North."""
    # Midpoint between 350° and 10° should be 0° (due North)
    mid_angle = interpolate_angle(350.0, 10.0, 0.5)
    assert abs(mid_angle - 0.0) < 1e-4

    # Midpoint between 10° and 350° should be 0°
    mid_angle_rev = interpolate_angle(10.0, 350.0, 0.5)
    assert abs(mid_angle_rev - 0.0) < 1e-4

    # One quarter from 350° towards 30° (span is 40°): 350 + 0.25 * 40 = 360 -> 0°
    assert abs(interpolate_angle(350.0, 30.0, 0.25) - 0.0) < 1e-4

    # Standard interpolation
    assert abs(interpolate_angle(40.0, 60.0, 0.5) - 50.0) < 1e-4


def test_exact_timestamp_match():
    """Verify that an AIS record matching T_SAR within ±5s is classified as EXACT_TIMESTAMP."""
    t_sar = datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc)
    track = AISTrack(mmsi=563001001, vessel_name="EXACT_TEST")
    track.add_record(
        AISRecord(
            mmsi=563001001,
            timestamp=t_sar + timedelta(seconds=2.0),
            latitude=1.2500,
            longitude=103.8500,
            sog=12.0,
            cog=45.0,
            heading=45.0,
        )
    )

    pos = AISTrackInterpolator.interpolate_track(track, t_sar)
    assert pos is not None
    assert pos.method == InterpolationMethodEnum.EXACT_TIMESTAMP
    assert pos.is_extrapolated is False
    assert pos.time_offset_seconds == 2.0
    assert pos.estimated_uncertainty_radius_m == AISTrackInterpolator.NOMINAL_GNSS_ERROR_M


def test_bounded_spherical_interpolation():
    """Verify spherical linear interpolation between two bounding AIS reports."""
    t_sar = datetime(2026, 11, 3, 12, 10, 0, tzinfo=timezone.utc)
    t1 = t_sar - timedelta(minutes=10)
    t2 = t_sar + timedelta(minutes=10)

    track = AISTrack(mmsi=563002002, vessel_name="INTERP_TEST")
    track.add_record(
        AISRecord(
            mmsi=563002002,
            timestamp=t1,
            latitude=1.2000,
            longitude=103.8000,
            sog=10.0,
            cog=350.0,
            heading=350.0,
        )
    )
    track.add_record(
        AISRecord(
            mmsi=563002002,
            timestamp=t2,
            latitude=1.2400,
            longitude=103.8400,
            sog=14.0,
            cog=10.0,
            heading=10.0,
        )
    )

    pos = AISTrackInterpolator.interpolate_track(track, t_sar)
    assert pos is not None
    assert pos.method == InterpolationMethodEnum.SPHERICAL_INTERPOLATION
    assert pos.is_extrapolated is False
    assert pos.is_stale is False

    # Midpoint coordinates (alpha = 0.5)
    assert abs(pos.latitude - 1.2200) < 1e-4
    assert abs(pos.longitude - 103.8200) < 1e-4

    # Kinematics
    assert abs(pos.sog - 12.0) < 1e-2
    # COG midpoint between 350° and 10° must wrap through 0°
    assert abs(pos.cog - 0.0) < 1e-2
    assert abs(pos.heading - 0.0) < 1e-2

    # Reporting interval is 20 minutes (1200 seconds)
    assert pos.reporting_interval_seconds == 1200.0
    assert pos.estimated_uncertainty_radius_m > AISTrackInterpolator.NOMINAL_GNSS_ERROR_M


def test_dead_reckoning_extrapolation_within_limit():
    """Verify forward dead-reckoning extrapolation within the 15-minute limit."""
    t_sar = datetime(2026, 11, 3, 12, 10, 0, tzinfo=timezone.utc)
    t1 = t_sar - timedelta(minutes=8)  # 8 minutes ago <= 15 minutes

    track = AISTrack(mmsi=563003003, vessel_name="DEAD_RECKON_TEST")
    track.add_record(
        AISRecord(
            mmsi=563003003,
            timestamp=t1,
            latitude=1.2500,
            longitude=103.8500,
            sog=12.0,  # 12 knots ~ 6.17 m/s
            cog=90.0,  # Heading East
            heading=90.0,
        )
    )

    pos = AISTrackInterpolator.interpolate_track(track, t_sar)
    assert pos is not None
    assert pos.method == InterpolationMethodEnum.DEAD_RECKONING_EXTRAPOLATION
    assert pos.is_extrapolated is True
    assert pos.extrapolation_duration_seconds == 480.0  # 8 minutes

    # Heading East: latitude should be approximately unchanged, longitude should increase
    assert abs(pos.latitude - 1.2500) < 1e-4
    assert pos.longitude > 103.8500

    # Uncertainty must be higher than bounded interpolation due to drift multiplier
    assert pos.estimated_uncertainty_radius_m > 30.0


def test_dead_reckoning_rejection_beyond_15_minutes():
    """Verify that dead-reckoning extrapolation is strictly refused beyond 15 minutes (900s)."""
    t_sar = datetime(2026, 11, 3, 12, 20, 0, tzinfo=timezone.utc)
    t1 = t_sar - timedelta(minutes=16)  # 16 minutes ago > 15 minutes limit

    track = AISTrack(mmsi=563004004, vessel_name="TOO_OLD_TEST")
    track.add_record(
        AISRecord(
            mmsi=563004004,
            timestamp=t1,
            latitude=1.2500,
            longitude=103.8500,
            sog=12.0,
            cog=45.0,
        )
    )

    # Must refuse extrapolation beyond 15m
    pos = AISTrackInterpolator.interpolate_track(track, t_sar)
    assert pos is None


def test_stale_track_detection():
    """Verify that bounded tracks with gaps exceeding 1 hour are flagged as stale with elevated uncertainty."""
    t_sar = datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc)
    t1 = t_sar - timedelta(minutes=40)
    t2 = t_sar + timedelta(minutes=30)  # Total interval = 70 minutes > 60 minutes threshold

    track = AISTrack(mmsi=563005005, vessel_name="STALE_TRACK_TEST")
    track.add_record(
        AISRecord(
            mmsi=563005005,
            timestamp=t1,
            latitude=1.2000,
            longitude=103.8000,
            sog=10.0,
            cog=45.0,
        )
    )
    track.add_record(
        AISRecord(
            mmsi=563005005,
            timestamp=t2,
            latitude=1.2800,
            longitude=103.8800,
            sog=10.0,
            cog=45.0,
        )
    )

    pos = AISTrackInterpolator.interpolate_track(track, t_sar)
    assert pos is not None
    assert pos.method == InterpolationMethodEnum.SPHERICAL_INTERPOLATION
    assert pos.is_stale is True
    assert pos.reporting_interval_seconds == 4200.0  # 70 minutes
    # Stale track incurs 1.5x uncertainty penalty
    assert pos.estimated_uncertainty_radius_m > 50.0


def test_dynamic_uncertainty_growth():
    """Verify that estimated positional uncertainty dynamically scales with interval and speed."""
    t_sar = datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc)

    # Fast vessel with long interval
    fast_track = AISTrack(mmsi=111111111)
    fast_track.add_record(AISRecord(mmsi=111111111, timestamp=t_sar - timedelta(minutes=10), latitude=1.0, longitude=1.0, sog=25.0))
    fast_track.add_record(AISRecord(mmsi=111111111, timestamp=t_sar + timedelta(minutes=10), latitude=1.1, longitude=1.1, sog=25.0))

    # Slow vessel with short interval
    slow_track = AISTrack(mmsi=222222222)
    slow_track.add_record(AISRecord(mmsi=222222222, timestamp=t_sar - timedelta(minutes=2), latitude=1.0, longitude=1.0, sog=5.0))
    slow_track.add_record(AISRecord(mmsi=222222222, timestamp=t_sar + timedelta(minutes=2), latitude=1.01, longitude=1.01, sog=5.0))

    fast_pos = AISTrackInterpolator.interpolate_track(fast_track, t_sar)
    slow_pos = AISTrackInterpolator.interpolate_track(slow_track, t_sar)

    assert fast_pos is not None and slow_pos is not None
    assert fast_pos.estimated_uncertainty_radius_m > slow_pos.estimated_uncertainty_radius_m


def test_interpolate_tracks_batch():
    """Verify batch interpolation across multiple tracks."""
    t_sar = datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc)

    valid_track = AISTrack(mmsi=333333333)
    valid_track.add_record(AISRecord(mmsi=333333333, timestamp=t_sar - timedelta(minutes=5), latitude=1.0, longitude=1.0, sog=10.0))
    valid_track.add_record(AISRecord(mmsi=333333333, timestamp=t_sar + timedelta(minutes=5), latitude=1.02, longitude=1.02, sog=10.0))

    expired_track = AISTrack(mmsi=444444444)
    expired_track.add_record(AISRecord(mmsi=444444444, timestamp=t_sar - timedelta(minutes=30), latitude=1.0, longitude=1.0, sog=10.0))

    results = AISTrackInterpolator.interpolate_tracks_batch([valid_track, expired_track], t_sar)
    # Only valid track should be included; expired track (>15m) should be omitted
    assert len(results) == 1
    assert results[0].mmsi == 333333333
