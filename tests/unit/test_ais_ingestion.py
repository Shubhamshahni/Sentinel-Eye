"""Unit tests for AIS vessel telemetry ingestion module (Track B)."""

from datetime import datetime, timezone
from pathlib import Path
import pytest

from core.contracts.ais_contract import AISRecord
from core.errors import ClientNotConfiguredError, ClientUnimplementedError, DataIngestionError, ValidationError
from core.ais.client import AISStreamClient
from core.ais.parser import LocalAISParser
from core.ais.validator import AISValidator


# ============================================================================
# AIS Validator Tests
# ============================================================================


def test_ais_validator_mmsi():
    """Verify MMSI formatting rules."""
    assert AISValidator.validate_mmsi(563001234)
    assert AISValidator.validate_mmsi("563001234")

    # Invalid digit counts
    assert not AISValidator.validate_mmsi(12345)
    assert not AISValidator.validate_mmsi("ABCDEFGHI")
    assert not AISValidator.validate_mmsi(1234567890)

    with pytest.raises(ValidationError):
        AISValidator.validate_mmsi("BAD_MMSI", raise_error=True)


def test_ais_validator_coordinates():
    """Verify coordinate bounds and AIS unavailable markers."""
    assert AISValidator.validate_coordinates(1.35, 103.82)
    assert AISValidator.validate_coordinates(-45.0, 170.0)

    # Standard out-of-bounds
    assert not AISValidator.validate_coordinates(92.0, 100.0)
    assert not AISValidator.validate_coordinates(0.0, -185.0)

    # AIS unavailable markers (91.0 / 181.0)
    assert not AISValidator.validate_coordinates(91.0, 100.0)
    assert not AISValidator.validate_coordinates(1.0, 181.0)


def test_ais_validator_speed_and_course():
    """Verify speed over ground and course over ground constraints."""
    assert AISValidator.validate_speed(14.5)
    assert AISValidator.validate_speed(0.0)
    assert AISValidator.validate_speed(None)
    assert not AISValidator.validate_speed(-1.0)
    assert not AISValidator.validate_speed(120.0)

    assert AISValidator.validate_course(180.0)
    assert AISValidator.validate_course(360.0)
    assert AISValidator.validate_course(None)
    assert not AISValidator.validate_course(-5.0)
    assert not AISValidator.validate_course(365.0)


def test_ais_validator_heading():
    """Verify heading constraints including 511 unavailable code."""
    assert AISValidator.validate_heading(0.0)
    assert AISValidator.validate_heading(359.0)
    assert AISValidator.validate_heading(511.0)
    assert AISValidator.validate_heading(None)
    assert not AISValidator.validate_heading(-1.0)
    assert not AISValidator.validate_heading(361.0)


# ============================================================================
# Local AIS Parser Tests & Sample Fixture Verification
# ============================================================================


def test_local_ais_parser_sample_csv_fixture(sample_ais_csv_path: Path):
    """Verify parsing the real sample fixture data/sample/ais/sample_ais.csv."""
    assert sample_ais_csv_path.exists()
    parser = LocalAISParser()
    records = parser.parse_file(sample_ais_csv_path)

    # Fixture contains 36 total rows: 34 valid records, 2 intentional malformed rows
    assert parser.total_records_processed == 36
    assert parser.valid_records_count == 34
    assert parser.rejected_records_count == 2
    assert len(records) == 34
    assert len(parser.rejection_reasons) == 2

    # Group into tracks by MMSI
    tracks = parser.parse_tracks(records)
    assert len(tracks) == 3
    assert 232000001 in tracks
    assert 232000002 in tracks
    assert 232000003 in tracks

    # Check track 1
    t1 = tracks[232000001]
    assert t1.point_count == 12
    assert t1.vessel_name == "SYNTH_CARGO_ALPHA"
    assert t1.records[0].timestamp <= t1.records[-1].timestamp


def test_local_ais_parser_csv_success():
    """Verify parser parses standard CSV string and normalizes column headers."""
    csv_data = """MMSI,BaseDateTime,LAT,LON,SOG,COG,Heading,VesselName
563001234,2026-11-03T10:00:00Z,1.2500,103.8000,12.5,180.0,179,PACIFIC_SENTINEL
563009999,2026-11-03T10:01:00Z,1.2600,103.8100,0.2,0.0,511,OCEAN_STAR
"""
    parser = LocalAISParser()
    records = parser.parse_csv_string(csv_data)

    assert len(records) == 2
    assert parser.total_records_processed == 2
    assert parser.valid_records_count == 2
    assert parser.rejected_records_count == 0

    assert records[0].mmsi == 563001234
    assert records[0].latitude == 1.2500
    assert records[0].sog == 12.5
    assert records[0].vessel_name == "PACIFIC_SENTINEL"

    assert records[1].mmsi == 563009999
    assert records[1].heading == 511.0


def test_local_ais_parser_corrupt_row_filtering():
    """Verify parser gracefully skips corrupted rows without crashing and increments rejection counters."""
    csv_dirty = """MMSI,BaseDateTime,LAT,LON,SOG,COG
563001111,2026-11-03T10:00:00Z,1.25,103.80,10.0,90.0
CORRUPT_MMSI,2026-11-03T10:00:00Z,1.25,103.80,10.0,90.0
563002222,2026-11-03T10:00:00Z,91.0,103.80,10.0,90.0
563003333,BAD_DATE,1.25,103.80,10.0,90.0
563004444,2026-11-03T10:00:00Z,1.25,103.80,10.0,90.0
563005555,2026-11-03T10:00:00Z,,103.80,10.0,90.0
"""
    parser = LocalAISParser()
    records = parser.parse_csv_string(csv_dirty)

    # Out of 6 rows, only row 1 and row 5 are completely valid
    assert len(records) == 2
    assert parser.total_records_processed == 6
    assert parser.valid_records_count == 2
    assert parser.rejected_records_count == 4
    assert len(parser.rejection_reasons) == 4
    assert records[0].mmsi == 563001111
    assert records[1].mmsi == 563004444


def test_local_ais_parser_json_array():
    """Verify parsing from JSON array."""
    json_data = """[
        {"mmsi": 563001234, "timestamp": "2026-11-03T10:00:00Z", "latitude": 1.25, "longitude": 103.80, "sog": 8.5},
        {"mmsi": 563001234, "timestamp": "2026-11-03T10:15:00Z", "latitude": 1.28, "longitude": 103.85, "sog": 8.7}
    ]"""
    parser = LocalAISParser()
    records = parser.parse_json_string(json_data)
    assert len(records) == 2
    assert records[0].mmsi == 563001234


def test_local_ais_parser_ndjson():
    """Verify parsing newline-delimited JSON (NDJSON)."""
    ndjson_data = """
{"mmsi": 563001234, "timestamp": "2026-11-03T10:00:00Z", "latitude": 1.25, "longitude": 103.80}
{"mmsi": 563009999, "timestamp": "2026-11-03T10:00:00Z", "latitude": 1.40, "longitude": 103.95}
"""
    parser = LocalAISParser()
    records = parser.parse_json_string(ndjson_data)
    assert len(records) == 2


def test_local_ais_parser_track_grouping():
    """Verify records are correctly sorted and grouped into AISTrack per MMSI."""
    r1 = AISRecord(mmsi=100000001, timestamp=datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc), latitude=1.0, longitude=103.0)
    r2 = AISRecord(mmsi=100000002, timestamp=datetime(2026, 11, 3, 10, 5, tzinfo=timezone.utc), latitude=2.0, longitude=104.0)
    r3 = AISRecord(mmsi=100000001, timestamp=datetime(2026, 11, 3, 10, 10, tzinfo=timezone.utc), latitude=1.1, longitude=103.1)

    parser = LocalAISParser()
    tracks = parser.parse_tracks([r1, r2, r3])

    assert len(tracks) == 2
    assert tracks[100000001].point_count == 2
    assert tracks[100000002].point_count == 1
    assert tracks[100000001].records[0].timestamp < tracks[100000001].records[1].timestamp


# ============================================================================
# AIS Stream Client Tests
# ============================================================================


def test_ais_stream_client_unconfigured():
    """Verify unconfigured client raises ClientNotConfiguredError on connect."""
    client = AISStreamClient(api_key=None, host=None, port=None)
    assert not client.is_connected()

    with pytest.raises(ClientNotConfiguredError):
        client.connect()


def test_ais_stream_client_configured_stub():
    """Verify configured client stub raises explicit ClientUnimplementedError."""
    client = AISStreamClient(api_key="mock_spire_key")
    with pytest.raises(ClientUnimplementedError) as exc_info:
        client.connect()
    assert "external network client stub" in str(exc_info.value)
