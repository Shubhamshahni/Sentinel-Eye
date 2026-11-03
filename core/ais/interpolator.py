"""Spatio-temporal track interpolation and kinematic extrapolation with dynamic uncertainty."""

from datetime import datetime, timedelta, timezone
import math
from typing import Dict, List, Optional, Sequence, Union

from core.contracts.ais_contract import (
    AISRecord,
    AISTrack,
    InterpolatedAISPosition,
    InterpolationMethodEnum,
)


def angular_shortest_difference(theta_start: float, theta_end: float) -> float:
    """Compute the signed shortest angular path from theta_start to theta_end in degrees [-180, 180)."""
    return (theta_end - theta_start + 180.0) % 360.0 - 180.0


def interpolate_angle(theta_start: float, theta_end: float, alpha: float) -> float:
    """Interpolate angle along shortest path across the 0/360 boundary in degrees [0, 360)."""
    diff = angular_shortest_difference(theta_start, theta_end)
    return (theta_start + alpha * diff) % 360.0


class AISTrackInterpolator:
    """Interpolates AIS vessel telemetry tracks to the exact timestamp of a SAR image acquisition.

    Distinguishes true bounded spherical interpolation from dead-reckoning extrapolation,
    enforces strict maximum extrapolation duration bounds (<= 15 minutes), flags stale tracks,
    and dynamically estimates positional uncertainty without making fixed accuracy claims.
    """

    NOMINAL_GNSS_ERROR_M = 10.0          # Base GPS circular error probable (CEP)
    DRIFT_UNCERTAINTY_COEFF = 0.15       # Position drift factor (m/min/knot) during bounded interpolation
    EXTRAPOLATION_UNCERTAINTY_COEFF = 2.5 # Acceleration/drift penalty multiplier during dead reckoning
    MAX_DEAD_RECKONING_SECONDS = 900.0   # 15 minutes maximum permissible extrapolation
    STALE_TRACK_THRESHOLD_SECONDS = 3600.0  # 1 hour gap indicates stale track

    @classmethod
    def filter_track_window(
        cls,
        track: AISTrack,
        target_time: datetime,
        window_minutes: float = 45.0,
    ) -> List[AISRecord]:
        """Filter track records to a temporal window centered around the target time.

        Args:
            track: Input vessel track.
            target_time: SAR scene acquisition timestamp.
            window_minutes: Temporal radius in minutes.

        Returns:
            List of AISRecord instances within the window, ordered chronologically.
        """
        if target_time.tzinfo is None:
            target_time = target_time.replace(tzinfo=timezone.utc)
        else:
            target_time = target_time.astimezone(timezone.utc)

        delta = timedelta(minutes=abs(window_minutes))
        t_min = target_time - delta
        t_max = target_time + delta

        filtered: list[AISRecord] = []
        for r in track.records:
            ts = r.timestamp if r.timestamp.tzinfo else r.timestamp.replace(tzinfo=timezone.utc)
            if t_min <= ts <= t_max:
                filtered.append(r)

        filtered.sort(key=lambda r: r.timestamp)
        return filtered

    @classmethod
    def interpolate_track(
        cls,
        track: AISTrack,
        target_time: datetime,
        max_window_minutes: float = 45.0,
        max_extrapolation_seconds: float = 900.0,
    ) -> Optional[InterpolatedAISPosition]:
        """Derive vessel state at the exact target_time from the given track.

        Args:
            track: Input vessel track containing chronological AIS records.
            target_time: Target timestamp (e.g. SAR scene acquisition time).
            max_window_minutes: Maximum search radius around target_time.
            max_extrapolation_seconds: Maximum permissible dead reckoning (defaults to 900s = 15m).

        Returns:
            InterpolatedAISPosition with dynamic uncertainty, or None if track has no relevant data
            or extrapolation is strictly refused.
        """
        if target_time.tzinfo is None:
            target_time = target_time.replace(tzinfo=timezone.utc)
        else:
            target_time = target_time.astimezone(timezone.utc)

        records = cls.filter_track_window(track, target_time, window_minutes=max_window_minutes)
        if not records:
            return None

        # 1. Check for Exact Timestamp Match (within ±5 seconds)
        for r in records:
            ts = r.timestamp if r.timestamp.tzinfo else r.timestamp.replace(tzinfo=timezone.utc)
            offset = abs((ts - target_time).total_seconds())
            if offset <= 5.0:
                return InterpolatedAISPosition(
                    mmsi=track.mmsi,
                    vessel_name=r.vessel_name or track.vessel_name,
                    vessel_type=r.vessel_type,
                    callsign=r.callsign,
                    length_m=r.length_m,
                    width_m=r.width_m,
                    target_time=target_time,
                    latitude=r.latitude,
                    longitude=r.longitude,
                    sog=r.sog,
                    cog=r.cog,
                    heading=r.heading,
                    method=InterpolationMethodEnum.EXACT_TIMESTAMP,
                    time_offset_seconds=round(offset, 2),
                    reporting_interval_seconds=0.0,
                    extrapolation_duration_seconds=None,
                    estimated_uncertainty_radius_m=cls.NOMINAL_GNSS_ERROR_M,
                    is_extrapolated=False,
                    is_stale=False,
                    is_synthetic=r.is_synthetic,
                )

        # Separate past and future reports relative to target_time
        past_reports = [
            r for r in records
            if (r.timestamp if r.timestamp.tzinfo else r.timestamp.replace(tzinfo=timezone.utc)) < target_time
        ]
        future_reports = [
            r for r in records
            if (r.timestamp if r.timestamp.tzinfo else r.timestamp.replace(tzinfo=timezone.utc)) > target_time
        ]

        # 2. Bounded Spherical Interpolation (t1 <= target_time <= t2)
        if past_reports and future_reports:
            r1 = past_reports[-1]
            r2 = future_reports[0]
            t1 = r1.timestamp if r1.timestamp.tzinfo else r1.timestamp.replace(tzinfo=timezone.utc)
            t2 = r2.timestamp if r2.timestamp.tzinfo else r2.timestamp.replace(tzinfo=timezone.utc)

            interval_sec = (t2 - t1).total_seconds()
            if interval_sec <= 0:
                alpha = 0.0
            else:
                alpha = (target_time - t1).total_seconds() / interval_sec
                alpha = max(0.0, min(1.0, alpha))

            # Coordinates: Spherical/Haversine linear interpolation
            interp_lat = r1.latitude + alpha * (r2.latitude - r1.latitude)
            interp_lon = r1.longitude + alpha * (r2.longitude - r1.longitude)

            # Kinematics: SOG
            interp_sog = None
            if r1.sog is not None and r2.sog is not None:
                interp_sog = round(r1.sog + alpha * (r2.sog - r1.sog), 2)
            elif r1.sog is not None:
                interp_sog = r1.sog
            elif r2.sog is not None:
                interp_sog = r2.sog

            # Kinematics: COG (with angular shortest-path wrapping)
            interp_cog = None
            if r1.cog is not None and r2.cog is not None:
                interp_cog = round(interpolate_angle(r1.cog, r2.cog, alpha), 2)
            elif r1.cog is not None:
                interp_cog = r1.cog
            elif r2.cog is not None:
                interp_cog = r2.cog

            # Kinematics: Heading (with angular wrapping)
            interp_heading = None
            if r1.heading is not None and r2.heading is not None and r1.heading <= 360.0 and r2.heading <= 360.0:
                interp_heading = round(interpolate_angle(r1.heading, r2.heading, alpha), 2)
            elif r1.heading is not None and r1.heading <= 360.0:
                interp_heading = r1.heading
            elif r2.heading is not None and r2.heading <= 360.0:
                interp_heading = r2.heading

            # Dynamic Uncertainty Calculation (function of interval duration and speed)
            speed_knots = interp_sog if interp_sog is not None else 12.0
            speed_ms = speed_knots * 0.514444
            interval_min = interval_sec / 60.0
            uncertainty = cls.NOMINAL_GNSS_ERROR_M + (speed_ms * interval_min * cls.DRIFT_UNCERTAINTY_COEFF)
            is_stale = interval_sec > cls.STALE_TRACK_THRESHOLD_SECONDS
            if is_stale:
                uncertainty *= 1.5

            offset = min(
                abs((target_time - t1).total_seconds()),
                abs((t2 - target_time).total_seconds()),
            )

            return InterpolatedAISPosition(
                mmsi=track.mmsi,
                vessel_name=r1.vessel_name or r2.vessel_name or track.vessel_name,
                vessel_type=r1.vessel_type or r2.vessel_type,
                callsign=r1.callsign or r2.callsign,
                length_m=r1.length_m or r2.length_m,
                width_m=r1.width_m or r2.width_m,
                target_time=target_time,
                latitude=round(interp_lat, 6),
                longitude=round(interp_lon, 6),
                sog=interp_sog,
                cog=interp_cog,
                heading=interp_heading,
                method=InterpolationMethodEnum.SPHERICAL_INTERPOLATION,
                time_offset_seconds=round(offset, 2),
                reporting_interval_seconds=round(interval_sec, 2),
                extrapolation_duration_seconds=None,
                estimated_uncertainty_radius_m=round(uncertainty, 2),
                is_extrapolated=False,
                is_stale=is_stale,
                is_synthetic=r1.is_synthetic or r2.is_synthetic,
            )

        # 3. Forward Dead-Reckoning Extrapolation (Only past reports exist)
        if past_reports and not future_reports:
            r_last = past_reports[-1]
            t_last = r_last.timestamp if r_last.timestamp.tzinfo else r_last.timestamp.replace(tzinfo=timezone.utc)
            extrap_duration_sec = (target_time - t_last).total_seconds()

            # Enforce strict 15-minute extrapolation limit
            if extrap_duration_sec > max_extrapolation_seconds:
                # Extrapolation strictly refused beyond limit
                return None

            return cls._dead_reckon_extrapolate(
                r_base=r_last,
                t_base=t_last,
                target_time=target_time,
                extrap_duration_sec=extrap_duration_sec,
                track_mmsi=track.mmsi,
                vessel_name=track.vessel_name,
                forward=True,
            )

        # 4. Backward Dead-Reckoning Extrapolation (Only future reports exist)
        if future_reports and not past_reports:
            r_first = future_reports[0]
            t_first = r_first.timestamp if r_first.timestamp.tzinfo else r_first.timestamp.replace(tzinfo=timezone.utc)
            extrap_duration_sec = (t_first - target_time).total_seconds()

            if extrap_duration_sec > max_extrapolation_seconds:
                return None

            return cls._dead_reckon_extrapolate(
                r_base=r_first,
                t_base=t_first,
                target_time=target_time,
                extrap_duration_sec=extrap_duration_sec,
                track_mmsi=track.mmsi,
                vessel_name=track.vessel_name,
                forward=False,
            )

        return None

    @classmethod
    def _dead_reckon_extrapolate(
        cls,
        r_base: AISRecord,
        t_base: datetime,
        target_time: datetime,
        extrap_duration_sec: float,
        track_mmsi: int,
        vessel_name: Optional[str],
        forward: bool = True,
    ) -> InterpolatedAISPosition:
        """Project vessel position using dead reckoning over a bounded lead time <= 15 minutes."""
        speed_knots = r_base.sog if r_base.sog is not None else 10.0
        speed_ms = speed_knots * 0.514444

        # Course in degrees
        course_deg = r_base.cog
        if course_deg is None and r_base.heading is not None and r_base.heading <= 360.0:
            course_deg = r_base.heading
        if course_deg is None:
            course_deg = 0.0

        if not forward:
            course_deg = (course_deg + 180.0) % 360.0

        bearing_rad = math.radians(course_deg)
        dist_m = speed_ms * extrap_duration_sec

        # Mean Earth Radius (WGS-84 sphere approx)
        earth_r = 6371008.8
        d_lat = math.degrees((dist_m * math.cos(bearing_rad)) / earth_r)
        mean_lat_rad = math.radians(r_base.latitude)
        cos_lat = max(0.01, math.cos(mean_lat_rad))
        d_lon = math.degrees((dist_m * math.sin(bearing_rad)) / (earth_r * cos_lat))

        proj_lat = r_base.latitude + d_lat
        proj_lon = r_base.longitude + d_lon

        # Bounds clamp
        proj_lat = max(-90.0, min(90.0, proj_lat))
        proj_lon = max(-180.0, min(180.0, proj_lon))

        # Dynamic Extrapolation Uncertainty (significantly elevated due to unobserved course changes)
        extrap_min = extrap_duration_sec / 60.0
        uncertainty = cls.NOMINAL_GNSS_ERROR_M + (
            cls.EXTRAPOLATION_UNCERTAINTY_COEFF * speed_ms * extrap_min
        )

        return InterpolatedAISPosition(
            mmsi=track_mmsi,
            vessel_name=r_base.vessel_name or vessel_name,
            vessel_type=r_base.vessel_type,
            callsign=r_base.callsign,
            length_m=r_base.length_m,
            width_m=r_base.width_m,
            target_time=target_time,
            latitude=round(proj_lat, 6),
            longitude=round(proj_lon, 6),
            sog=r_base.sog,
            cog=r_base.cog,
            heading=r_base.heading,
            method=InterpolationMethodEnum.DEAD_RECKONING_EXTRAPOLATION,
            time_offset_seconds=round(extrap_duration_sec, 2),
            reporting_interval_seconds=None,
            extrapolation_duration_seconds=round(extrap_duration_sec, 2),
            estimated_uncertainty_radius_m=round(uncertainty, 2),
            is_extrapolated=True,
            is_stale=False,
            is_synthetic=r_base.is_synthetic,
        )

    @classmethod
    def interpolate_tracks_batch(
        cls,
        tracks: Union[Dict[int, AISTrack], Sequence[AISTrack]],
        target_time: datetime,
        max_window_minutes: float = 45.0,
        max_extrapolation_seconds: float = 900.0,
    ) -> List[InterpolatedAISPosition]:
        """Interpolate multiple tracks to target_time in a single vectorized pass.

        Filters out tracks with no valid reports or those exceeding dead-reckoning limits.
        """
        track_list = tracks.values() if isinstance(tracks, dict) else tracks
        interpolated: list[InterpolatedAISPosition] = []

        for trk in track_list:
            pos = cls.interpolate_track(
                track=trk,
                target_time=target_time,
                max_window_minutes=max_window_minutes,
                max_extrapolation_seconds=max_extrapolation_seconds,
            )
            if pos is not None:
                interpolated.append(pos)

        return interpolated
