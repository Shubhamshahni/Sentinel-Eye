"""Unit tests for TemporalMismatchDetector and temporal guardrail defense."""

from datetime import datetime, timezone
from pathlib import Path
import pytest

from core.ais.mismatch import TemporalMismatchDetector
from core.ais.parser import LocalAISParser
from core.ais.synthetic import SyntheticAISFixtureGenerator
from core.contracts.ais_contract import (
    AISRecord,
    AISTrack,
    TemporalMismatchStatusEnum,
)
from core.errors import TemporalMismatchError


def test_empty_ais_dataset_handling():
    """Verify empty AIS datasets are safely rejected without crashing."""
    sar_time = datetime(2026, 9, 7, 6, 15, 0, tzinfo=timezone.utc)
    report = TemporalMismatchDetector.check_temporal_overlap(
        ais_data=[],
        sar_time=sar_time,
        sar_scene_id="TEST_EMPTY_SCENE",
    )
    assert report.status == TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW
    assert report.attribution_permitted is False
    assert report.ais_record_count == 0

    with pytest.raises(TemporalMismatchError) as exc_info:
        TemporalMismatchDetector.assert_attribution_allowed(report)
    assert "Attribution blocked" in str(exc_info.value)


def test_real_jan_2025_ais_vs_sept_2026_sar_mismatch():
    """Verify that real AIS telemetry dated January 1, 2025 cannot be matched against September 7, 2026 SAR.

    This test enforces the critical data limitation guardrail: historical AIS data from 2025
    must never be used to manufacture attribution against a 2026 radar scene (~614 days gap).
    """
    jan_2025_record = AISRecord(
        mmsi=232000001,
        timestamp=datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
        latitude=50.9200,
        longitude=1.2200,
        sog=12.2,
        cog=46.0,
    )

    # Real Sentinel-1 scene timestamp: September 7, 2026
    sar_time_sept_2026 = datetime(2026, 9, 7, 6, 15, 0, tzinfo=timezone.utc)

    report = TemporalMismatchDetector.check_temporal_overlap(
        ais_data=[jan_2025_record],
        sar_time=sar_time_sept_2026,
        tolerance_minutes=60.0,
        sar_scene_id="S1A_IW_GRDH_20260907",
    )

    # Must be classified as disjoint
    assert report.status == TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW
    assert report.attribution_permitted is False
    assert report.temporal_gap_days is not None
    # Verify temporal gap is ~614 days (> 600 days)
    assert report.temporal_gap_days > 600.0
    assert "TEMPORAL MISMATCH DETECTED" in report.message

    # Enforce strict guardrail assertion
    with pytest.raises(TemporalMismatchError) as exc_info:
        TemporalMismatchDetector.assert_attribution_allowed(report)
    assert "Correlation aborted" in str(exc_info.value)


def test_sample_csv_ais_vs_sept_2026_sar_mismatch(sample_ais_csv_path: Path):
    """Verify that sample CSV AIS file is also disjoint from September 7, 2026 SAR."""
    parser = LocalAISParser()
    records = parser.parse_file(sample_ais_csv_path)
    assert len(records) > 0

    sar_time_sept_2026 = datetime(2026, 9, 7, 6, 15, 0, tzinfo=timezone.utc)
    report = TemporalMismatchDetector.check_temporal_overlap(
        ais_data=records,
        sar_time=sar_time_sept_2026,
        tolerance_minutes=60.0,
        sar_scene_id="S1A_IW_GRDH_20260907",
    )

    assert report.status == TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW
    assert report.attribution_permitted is False
    assert report.temporal_gap_days is not None
    assert report.temporal_gap_days > 50.0


def test_real_jan_2025_ais_vs_nov_2026_sar_mismatch(sample_ais_csv_path: Path):
    """Verify that sample AIS is also rejected against canonical synthetic SAR date (Nov 3, 2026)."""
    parser = LocalAISParser()
    records = parser.parse_file(sample_ais_csv_path)

    sar_time_nov_2026 = datetime(2026, 11, 3, 17, 32, 27, tzinfo=timezone.utc)
    report = TemporalMismatchDetector.check_temporal_overlap(
        ais_data=records,
        sar_time=sar_time_nov_2026,
        tolerance_minutes=45.0,
        sar_scene_id="SYNTHETIC_S1_MALACCA",
    )

    assert report.status == TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW
    assert report.attribution_permitted is False
    assert report.temporal_gap_days is not None
    assert report.temporal_gap_days > 0.0


def test_synchronized_temporal_overlap():
    """Verify that temporally aligned telemetry passes validation with SYNCHRONIZED status."""
    sar_time = datetime(2026, 11, 3, 17, 32, 27, tzinfo=timezone.utc)

    # Generate synchronized tracks using synthetic generator
    tracks = SyntheticAISFixtureGenerator.generate_scenario_tracks(
        scenario_name="strait_of_malacca_spill",
        base_time=sar_time,
        duration_minutes=60.0,
    )

    report = TemporalMismatchDetector.check_temporal_overlap(
        ais_data=list(tracks.values()),
        sar_time=sar_time,
        tolerance_minutes=45.0,
        sar_scene_id="SYNTHETIC_S1_MALACCA",
    )

    assert report.status == TemporalMismatchStatusEnum.SYNCHRONIZED
    assert report.attribution_permitted is True
    assert report.temporal_gap_days == 0.0
    assert report.is_synthetic is True

    # Guardrail must not raise
    TemporalMismatchDetector.assert_attribution_allowed(report)


def test_future_disjoint_temporal_window():
    """Verify that AIS data occurring in the future relative to SAR scene is properly flagged."""
    sar_time = datetime(2026, 11, 3, 12, 0, 0, tzinfo=timezone.utc)
    # AIS records starting 5 days in the future
    future_time = datetime(2026, 11, 8, 12, 0, 0, tzinfo=timezone.utc)
    rec = AISRecord(
        mmsi=123456789,
        timestamp=future_time,
        latitude=1.25,
        longitude=103.85,
        sog=10.0,
    )

    report = TemporalMismatchDetector.check_temporal_overlap(
        ais_data=[rec],
        sar_time=sar_time,
        tolerance_minutes=60.0,
        sar_scene_id="FUTURE_TEST",
    )

    assert report.status == TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW
    assert report.attribution_permitted is False
    assert report.temporal_gap_days >= 4.9


def test_offset_synthetic_mismatch_generator():
    """Verify helper for creating offset synthetic datasets triggers the mismatch detector."""
    sar_time = datetime(2026, 11, 3, 17, 32, 27, tzinfo=timezone.utc)
    mismatched_records = SyntheticAISFixtureGenerator.generate_temporally_mismatched_dataset(
        scenario_name="strait_of_malacca_spill",
        base_time=sar_time,
        offset_days=300.0,
    )

    report = TemporalMismatchDetector.check_temporal_overlap(
        ais_data=mismatched_records,
        sar_time=sar_time,
        tolerance_minutes=60.0,
    )

    assert report.status == TemporalMismatchStatusEnum.DISJOINT_TEMPORAL_WINDOW
    assert report.attribution_permitted is False
    assert report.temporal_gap_days >= 299.0
