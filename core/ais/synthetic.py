"""Independent synthetic AIS fixture generator for demonstration and pipeline testing."""

from datetime import datetime, timedelta, timezone
import math
from typing import Dict, List, Optional

from core.contracts.ais_contract import AISRecord, AISTrack


class SyntheticAISFixtureGenerator:
    """Generates deterministic synthetic AIS telemetry fixtures for canonical surveillance scenarios.

    Strict Architectural Separation:
    - Operates completely independently of SAR detector outputs and radar ground truth.
    - Generates realistic multi-track maritime datasets with diverse operational conditions:
      1. Cooperative continuous reporting vessels.
      2. Unmatched AIS vessels (outside scene extent or below radar threshold).
      3. Missing-record vessels with large transmission gaps (testing extrapolation refusal).
      4. Non-reporting dark vessels (simulated physical craft with zero AIS broadcasts).
      5. Disjoint/temporally mismatched datasets for guardrail validation.
    - Explicitly flags every generated record and track with is_synthetic=True.
    """

    EARTH_RADIUS_M = 6371008.8

    @classmethod
    def generate_scenario_tracks(
        cls,
        scenario_name: str,
        base_time: datetime,
        duration_minutes: float = 60.0,
        sample_interval_seconds: float = 180.0,
        include_silent_gap: bool = True,
    ) -> Dict[int, AISTrack]:
        """Generate independent synthetic AIS tracks corresponding to a canonical scenario.

        Args:
            scenario_name: 'strait_of_malacca_spill' or 'coastal_patrol'.
            base_time: Nominal scene acquisition timestamp (UTC).
            duration_minutes: Total temporal duration of generated track history (default 60m).
            sample_interval_seconds: Reporting interval between successive AIS broadcasts (default 3m).
            include_silent_gap: If True, includes a vessel with an unbridgeable telemetry gap (default True).

        Returns:
            Dictionary mapping MMSI to AISTrack.
        """
        if base_time.tzinfo is None:
            base_time = base_time.replace(tzinfo=timezone.utc)
        else:
            base_time = base_time.astimezone(timezone.utc)

        norm_name = scenario_name.strip().lower()
        if "malacca" in norm_name:
            return cls._generate_malacca_tracks(
                base_time=base_time,
                duration_minutes=duration_minutes,
                interval_seconds=sample_interval_seconds,
                include_silent_gap=include_silent_gap,
            )
        elif "coastal" in norm_name or "patrol" in norm_name:
            return cls._generate_coastal_tracks(
                base_time=base_time,
                duration_minutes=duration_minutes,
                interval_seconds=sample_interval_seconds,
            )
        else:
            raise ValueError(f"Unknown scenario '{scenario_name}'. Expected 'strait_of_malacca_spill' or 'coastal_patrol'.")

    @classmethod
    def generate_temporally_mismatched_dataset(
        cls,
        scenario_name: str,
        base_time: datetime,
        offset_days: float = 614.5,
    ) -> List[AISRecord]:
        """Generate an AIS dataset offset by a substantial temporal delta (e.g. 614.5 days).

        Used to rigorously test the TemporalMismatchDetector gate and ensure attribution is aborted.
        """
        offset_base_time = base_time - timedelta(days=abs(offset_days))
        tracks = cls.generate_scenario_tracks(
            scenario_name=scenario_name,
            base_time=offset_base_time,
            duration_minutes=60.0,
        )
        records: list[AISRecord] = []
        for trk in tracks.values():
            records.extend(trk.records)
        return records

    @classmethod
    def _generate_malacca_tracks(
        cls,
        base_time: datetime,
        duration_minutes: float,
        interval_seconds: float,
        include_silent_gap: bool = True,
    ) -> Dict[int, AISTrack]:
        """Simulate high-traffic strait commercial traffic (Malacca / Singapore strait lane)."""
        center_lat = 1.2500
        center_lon = 103.8500

        # Scenario vessel definitions: coordinates, speeds, headings, dimensions
        vessel_defs = [
            # 1. Cooperative VLCC Crude Tanker
            {
                "mmsi": 563001001,
                "name": "SYN_MT_OCEAN_PIONEER",
                "type": "Tanker",
                "callsign": "SYN_9V1A",
                "ref_lat": center_lat + 0.0125,
                "ref_lon": center_lon - 0.0030,
                "sog": 12.5,
                "cog": 65.0,
                "heading": 65.0,
                "length_m": 280.0,
                "width_m": 45.0,
                "mode": "continuous",
            },
            # 2. Cooperative Ultra-Large Container Ship
            {
                "mmsi": 563002002,
                "name": "SYN_MV_MALACCA_STAR",
                "type": "Cargo",
                "callsign": "SYN_9V2B",
                "ref_lat": center_lat - 0.0020,
                "ref_lon": center_lon - 0.0090,
                "sog": 18.2,
                "cog": 245.0,
                "heading": 245.0,
                "length_m": 200.0,
                "width_m": 32.0,
                "mode": "continuous",
            },
            # 3. Cooperative Bulk Carrier
            {
                "mmsi": 563003003,
                "name": "SYN_MV_PACIFIC_INTEGRITY",
                "type": "Cargo",
                "callsign": "SYN_9V3C",
                "ref_lat": center_lat - 0.0110,
                "ref_lon": center_lon - 0.0045,
                "sog": 11.0,
                "cog": 60.0,
                "heading": 60.0,
                "length_m": 150.0,
                "width_m": 25.0,
                "mode": "continuous",
            },
            # 4. Cooperative Coastal Trader
            {
                "mmsi": 563004004,
                "name": "SYN_MV_STRAIT_TRADER",
                "type": "Cargo",
                "callsign": "SYN_9V4D",
                "ref_lat": center_lat - 0.0145,
                "ref_lon": center_lon + 0.0080,
                "sog": 9.5,
                "cog": 240.0,
                "heading": 240.0,
                "length_m": 90.0,
                "width_m": 16.0,
                "mode": "continuous",
            },
            # 5. Missing-Record Vessel: Ceases broadcasting 25 minutes prior to base_time (or continuous if include_silent_gap=False)
            {
                "mmsi": 563005005,
                "name": "SYN_OSV_SOUTHERN_SEAS",
                "type": "Other",
                "callsign": "SYN_9V5E",
                "ref_lat": center_lat + 0.0035,
                "ref_lon": center_lon + 0.0055,
                "sog": 8.0,
                "cog": 15.0,
                "heading": 15.0,
                "length_m": 65.0,
                "width_m": 12.0,
                "mode": "silent_gap" if include_silent_gap else "continuous",
            },
            # 6. Unmatched AIS Vessel: Transits ~4.5 km outside radar scene bounding box
            {
                "mmsi": 563099999,
                "name": "SYN_MV_BYSTANDER_EAST",
                "type": "Cargo",
                "callsign": "SYN_9V9Z",
                "ref_lat": center_lat + 0.0450,
                "ref_lon": center_lon + 0.0400,
                "sog": 14.0,
                "cog": 70.0,
                "heading": 70.0,
                "length_m": 120.0,
                "width_m": 20.0,
                "mode": "continuous",
            },
            # NOTE: Physical vessel #5 from SAR scene (small craft at row 100, col 100)
            # is intentionally OMITTED completely from AIS telemetry to represent a Non-Reporting Dark Vessel.
        ]

        return cls._build_tracks_from_defs(
            vessel_defs=vessel_defs,
            base_time=base_time,
            duration_minutes=duration_minutes,
            interval_seconds=interval_seconds,
        )

    @classmethod
    def _generate_coastal_tracks(
        cls,
        base_time: datetime,
        duration_minutes: float,
        interval_seconds: float,
    ) -> Dict[int, AISTrack]:
        """Simulate coastal surveillance patrol zone (Dover Strait coastal traffic)."""
        center_lat = 51.1500
        center_lon = 1.4500

        vessel_defs = [
            # 1. Cooperative Coastal Cargo
            {
                "mmsi": 235001001,
                "name": "SYN_MV_DOVER_TRADER",
                "type": "Cargo",
                "callsign": "SYN_2AAA",
                "ref_lat": center_lat - 0.0035,
                "ref_lon": center_lon - 0.0080,
                "sog": 10.0,
                "cog": 90.0,
                "heading": 90.0,
                "length_m": 85.0,
                "width_m": 14.0,
                "mode": "continuous",
            },
            # 2. Cooperative Coastal Patrol Vessel
            {
                "mmsi": 235003003,
                "name": "SYN_HMS_ARCHER",
                "type": "Law Enforcement",
                "callsign": "SYN_2CCC",
                "ref_lat": center_lat + 0.0080,
                "ref_lon": center_lon + 0.0020,
                "sog": 16.5,
                "cog": 180.0,
                "heading": 180.0,
                "length_m": 45.0,
                "width_m": 8.0,
                "mode": "continuous",
            },
            # 3. Cooperative Commercial Ferry
            {
                "mmsi": 235004004,
                "name": "SYN_PRIDE_OF_KENT",
                "type": "Passenger",
                "callsign": "SYN_2DDD",
                "ref_lat": center_lat - 0.0110,
                "ref_lon": center_lon + 0.0090,
                "sog": 19.5,
                "cog": 270.0,
                "heading": 270.0,
                "length_m": 160.0,
                "width_m": 26.0,
                "mode": "continuous",
            },
            # 4. Unmatched AIS Traffic: Fishing trawler well offshore outside radar footprint
            {
                "mmsi": 235099999,
                "name": "SYN_FV_CHANNEL_SPIRIT",
                "type": "Fishing",
                "callsign": "SYN_2ZZZ",
                "ref_lat": center_lat - 0.0600,
                "ref_lon": center_lon - 0.0400,
                "sog": 6.5,
                "cog": 135.0,
                "heading": 135.0,
                "length_m": 25.0,
                "width_m": 6.0,
                "mode": "continuous",
            },
            # NOTE: Suspect coastal craft (row 320, col 350 in SAR scene)
            # is intentionally OMITTED completely from AIS to simulate Non-Reporting Dark Vessel.
        ]

        return cls._build_tracks_from_defs(
            vessel_defs=vessel_defs,
            base_time=base_time,
            duration_minutes=duration_minutes,
            interval_seconds=interval_seconds,
        )

    @classmethod
    def _build_tracks_from_defs(
        cls,
        vessel_defs: List[Dict],
        base_time: datetime,
        duration_minutes: float,
        interval_seconds: float,
    ) -> Dict[int, AISTrack]:
        """Synthesize chronological tracks given vessel trajectory descriptors."""
        half_duration = timedelta(minutes=duration_minutes / 2.0)
        start_time = base_time - half_duration
        end_time = base_time + half_duration

        total_steps = int((duration_minutes * 60.0) / interval_seconds) + 1
        tracks: Dict[int, AISTrack] = {}

        for vdef in vessel_defs:
            mmsi = vdef["mmsi"]
            track = AISTrack(mmsi=mmsi, vessel_name=vdef["name"])
            mode = vdef.get("mode", "continuous")

            ref_lat = vdef["ref_lat"]
            ref_lon = vdef["ref_lon"]
            sog_knots = vdef["sog"]
            cog_deg = vdef["cog"]
            heading_deg = vdef["heading"]
            speed_ms = sog_knots * 0.514444

            bearing_rad = math.radians(cog_deg)

            for step in range(total_steps):
                ts = start_time + timedelta(seconds=step * interval_seconds)
                time_from_base_sec = (ts - base_time).total_seconds()

                # Missing-record case: Stop broadcasting 25 minutes prior to base_time
                if mode == "silent_gap" and ts >= (base_time - timedelta(minutes=25.0)):
                    continue

                # Compute position at timestamp ts relative to ref position at base_time
                dist_m = speed_ms * time_from_base_sec
                d_lat = math.degrees((dist_m * math.cos(bearing_rad)) / cls.EARTH_RADIUS_M)
                cos_lat = max(0.01, math.cos(math.radians(ref_lat)))
                d_lon = math.degrees((dist_m * math.sin(bearing_rad)) / (cls.EARTH_RADIUS_M * cos_lat))

                lat = round(ref_lat + d_lat, 6)
                lon = round(ref_lon + d_lon, 6)

                rec = AISRecord(
                    mmsi=mmsi,
                    timestamp=ts,
                    latitude=lat,
                    longitude=lon,
                    sog=sog_knots,
                    cog=cog_deg,
                    heading=heading_deg,
                    nav_status="Under way using engine",
                    vessel_type=vdef["type"],
                    vessel_name=vdef["name"],
                    callsign=vdef["callsign"],
                    length_m=vdef.get("length_m"),
                    width_m=vdef.get("width_m"),
                    is_synthetic=True,
                )
                track.add_record(rec)

            tracks[mmsi] = track

        return tracks
