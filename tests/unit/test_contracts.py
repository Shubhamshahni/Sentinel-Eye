"""Unit tests for common data contracts across all domain tracks."""

from datetime import datetime, timezone
import pytest
from pydantic import ValidationError as PydanticValidationError

from core.contracts import (
    AISRecord,
    AISTrack,
    BoundingBox,
    DarkVesselCandidate,
    DriftRequest,
    GeoPoint,
    OceanCurrentGrid,
    OilSpillPolygon,
    PolarizationEnum,
    SARProductType,
    SARSceneMetadata,
    SARTile,
    TimestampRange,
    VesselDetection,
    VesselDetectionResult,
)


# ============================================================================
# Primitive Types Tests
# ============================================================================


def test_geopoint_valid():
    """Verify valid GeoPoint creation and tuple conversion."""
    pt = GeoPoint(lat=1.290270, lon=103.851959)
    assert pt.lat == 1.290270
    assert pt.lon == 103.851959
    assert pt.to_tuple() == (1.290270, 103.851959)
    dumped = pt.model_dump()
    assert dumped["lat"] == 1.290270


def test_geopoint_invalid_bounds():
    """Verify GeoPoint rejects coordinates outside WGS-84 boundaries."""
    with pytest.raises(PydanticValidationError):
        GeoPoint(lat=95.0, lon=100.0)

    with pytest.raises(PydanticValidationError):
        GeoPoint(lat=-91.0, lon=100.0)

    with pytest.raises(PydanticValidationError):
        GeoPoint(lat=0.0, lon=185.0)

    with pytest.raises(PydanticValidationError):
        GeoPoint(lat=0.0, lon=-181.0)


def test_bounding_box_valid():
    """Verify valid BoundingBox creation, containment, and GeoJSON export."""
    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=2.0, max_lon=104.0)
    assert bbox.contains(GeoPoint(lat=1.5, lon=103.5))
    assert not bbox.contains(GeoPoint(lat=2.5, lon=103.5))
    assert bbox.to_tuple() == (1.0, 103.0, 2.0, 104.0)

    geojson = bbox.to_geojson_polygon()
    assert geojson["type"] == "Polygon"
    assert len(geojson["coordinates"][0]) == 5
    assert geojson["coordinates"][0][0] == [103.0, 1.0]


def test_bounding_box_invalid_inversion():
    """Verify BoundingBox rejects min > max inversions."""
    with pytest.raises(PydanticValidationError):
        BoundingBox(min_lat=2.0, min_lon=103.0, max_lat=1.0, max_lon=104.0)

    with pytest.raises(PydanticValidationError):
        BoundingBox(min_lat=1.0, min_lon=105.0, max_lat=2.0, max_lon=104.0)


def test_timestamp_range_valid():
    """Verify TimestampRange interval validation."""
    t1 = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)
    tr = TimestampRange(start_time=t1, end_time=t2)
    assert tr.contains(datetime(2026, 11, 1, 18, 0, tzinfo=timezone.utc))
    assert not tr.contains(datetime(2026, 11, 3, 0, 0, tzinfo=timezone.utc))


def test_timestamp_range_invalid_order():
    """Verify TimestampRange rejects start > end."""
    t1 = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
    with pytest.raises(PydanticValidationError):
        TimestampRange(start_time=t1, end_time=t2)


# ============================================================================
# SAR Contracts Tests
# ============================================================================


def test_sar_scene_metadata_valid():
    """Verify SARSceneMetadata creation with valid parameters."""
    meta = SARSceneMetadata(
        scene_id="S1A_IW_GRDH_1SDV_20231015T061214_TEST",
        acquisition_time=datetime(2023, 10, 15, 6, 12, 14, tzinfo=timezone.utc),
        sensor_mode="IW",
        polarizations=[PolarizationEnum.VV, PolarizationEnum.VH],
        product_type=SARProductType.GRD,
        footprint={
            "type": "Polygon",
            "coordinates": [[[103.0, 1.0], [104.0, 1.0], [104.0, 2.0], [103.0, 2.0], [103.0, 1.0]]],
        },
        pixel_spacing=10.0,
        calibration_constant=-83.0,
    )
    assert meta.scene_id.startswith("S1A_")
    assert len(meta.polarizations) == 2
    assert meta.pixel_spacing == 10.0
    dumped = meta.model_dump()
    assert dumped["sensor_mode"] == "IW"


def test_sar_scene_metadata_invalid_pixel_spacing():
    """Verify SARSceneMetadata rejects negative or zero pixel spacing."""
    with pytest.raises(PydanticValidationError):
        SARSceneMetadata(
            scene_id="TEST_SCENE",
            acquisition_time=datetime.now(timezone.utc),
            polarizations=[PolarizationEnum.VV],
            footprint={"type": "Polygon", "coordinates": []},
            pixel_spacing=-5.0,
        )


def test_sar_tile_valid():
    """Verify SARTile creation with bounding box."""
    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=2.0, max_lon=104.0)
    tile = SARTile(
        z=10,
        x=512,
        y=256,
        bbox=bbox,
        shape=(256, 256),
        dtype="float32",
    )
    assert tile.shape == (256, 256)
    assert tile.bbox.min_lat == 1.0


# ============================================================================
# AIS Contracts Tests
# ============================================================================


def test_ais_record_valid():
    """Verify valid AISRecord attributes."""
    record = AISRecord(
        mmsi=563001234,
        timestamp=datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc),
        latitude=1.25,
        longitude=103.80,
        sog=12.4,
        cog=185.0,
        heading=184.0,
        nav_status="under way using engine",
        vessel_name="PACIFIC_SENTINEL",
    )
    assert record.mmsi == 563001234
    assert record.sog == 12.4
    assert record.cog == 185.0
    dumped = record.model_dump()
    assert dumped["mmsi"] == 563001234


def test_ais_record_invalid_mmsi():
    """Verify AISRecord rejects non-9-digit MMSIs."""
    with pytest.raises(PydanticValidationError):
        AISRecord(
            mmsi=12345678,
            timestamp=datetime.now(timezone.utc),
            latitude=1.0,
            longitude=103.0,
        )

    with pytest.raises(PydanticValidationError):
        AISRecord(
            mmsi=1234567890,
            timestamp=datetime.now(timezone.utc),
            latitude=1.0,
            longitude=103.0,
        )


def test_ais_record_invalid_coordinates():
    """Verify AISRecord rejects out-of-range coordinates."""
    with pytest.raises(PydanticValidationError):
        AISRecord(
            mmsi=563001234,
            timestamp=datetime.now(timezone.utc),
            latitude=95.0,
            longitude=103.0,
        )

    with pytest.raises(PydanticValidationError):
        AISRecord(
            mmsi=563001234,
            timestamp=datetime.now(timezone.utc),
            latitude=1.0,
            longitude=-190.0,
        )


def test_ais_track_assembly():
    """Verify AISTrack chronological sorting and duration calculation."""
    track = AISTrack(mmsi=563001234, vessel_name="SENTINEL_ONE")
    t1 = datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 3, 10, 30, tzinfo=timezone.utc)
    t3 = datetime(2026, 11, 3, 11, 0, tzinfo=timezone.utc)

    # Insert out of order
    track.add_record(AISRecord(mmsi=563001234, timestamp=t3, latitude=1.3, longitude=103.9))
    track.add_record(AISRecord(mmsi=563001234, timestamp=t1, latitude=1.1, longitude=103.7))
    track.add_record(AISRecord(mmsi=563001234, timestamp=t2, latitude=1.2, longitude=103.8))

    assert track.point_count == 3
    assert track.records[0].timestamp == t1
    assert track.records[1].timestamp == t2
    assert track.records[2].timestamp == t3
    assert track.duration_seconds() == 3600.0


# ============================================================================
# CMEMS Contracts Tests
# ============================================================================


def test_ocean_current_grid_valid():
    """Verify OceanCurrentGrid dimensions matching and validity."""
    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=1.2, max_lon=103.2)
    lats = [1.0, 1.1, 1.2]
    lons = [103.0, 103.1]
    u = [[0.1, 0.2], [0.15, 0.25], [0.12, 0.22]]
    v = [[-0.05, -0.08], [-0.04, -0.07], [-0.03, -0.06]]

    grid = OceanCurrentGrid(
        dataset_id="test_cmems_grid",
        timestamp=datetime.now(timezone.utc),
        bbox=bbox,
        latitudes=lats,
        longitudes=lons,
        u_velocity=u,
        v_velocity=v,
    )
    assert len(grid.latitudes) == 3
    assert len(grid.longitudes) == 2
    dumped = grid.model_dump()
    assert dumped["dataset_id"] == "test_cmems_grid"


def test_ocean_current_grid_dimension_mismatch():
    """Verify OceanCurrentGrid rejects velocity matrices with mismatched row/col counts."""
    bbox = BoundingBox(min_lat=1.0, min_lon=103.0, max_lat=1.2, max_lon=103.2)
    lats = [1.0, 1.1, 1.2]  # 3 rows
    lons = [103.0, 103.1]   # 2 cols
    bad_u = [[0.1, 0.2], [0.15, 0.25]]  # Only 2 rows!
    v = [[-0.05, -0.08], [-0.04, -0.07], [-0.03, -0.06]]

    with pytest.raises(PydanticValidationError):
        OceanCurrentGrid(
            dataset_id="mismatch_test",
            timestamp=datetime.now(timezone.utc),
            bbox=bbox,
            latitudes=lats,
            longitudes=lons,
            u_velocity=bad_u,
            v_velocity=v,
        )


def test_drift_request_valid():
    """Verify DriftRequest validation and defaults."""
    req = DriftRequest(
        start_point=GeoPoint(lat=1.25, lon=103.85),
        start_time=datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc),
        duration_hours=24.0,
        particle_count=500,
    )
    assert req.duration_hours == 24.0
    assert req.particle_count == 500
    assert req.timestep_seconds == 3600


# ============================================================================
# Detection & Dark Vessel Contracts Tests
# ============================================================================


def test_vessel_detection_contract():
    """Verify VesselDetection validation and properties."""
    det = VesselDetection(
        detection_id="DET_20261103_001",
        confidence=0.94,
        bbox=(120.0, 340.0, 160.0, 390.0),
        location=GeoPoint(lat=1.35, lon=104.12),
        estimated_length_m=180.0,
        estimated_width_m=28.0,
        center_pixel=(140.0, 365.0),
        estimated_heading_deg=65.0,
        peak_vv_db=3.5,
        peak_vh_db=-2.5,
        rcs_contrast_db=18.5,
        pixel_count=85,
        explainability_flags=["High RCS contrast", "Strong depolarization"],
    )
    assert det.confidence == 0.94
    assert det.location.lat == 1.35
    assert det.center_pixel == (140.0, 365.0)
    assert det.estimated_heading_deg == 65.0
    assert det.is_simulated_ground_truth is False
    dumped = det.model_dump()
    assert dumped["detection_id"] == "DET_20261103_001"
    assert dumped["rcs_contrast_db"] == 18.5


def test_vessel_detection_result_contract():
    """Verify VesselDetectionResult container validation."""
    det = VesselDetection(
        detection_id="VESSEL_001",
        confidence=0.88,
        bbox=(100.0, 100.0, 110.0, 110.0),
        location=GeoPoint(lat=1.25, lon=103.85),
    )
    res = VesselDetectionResult(
        scene_id="SCENE_TEST_001",
        vessels=[det],
        total_vessels_detected=1,
        execution_time_ms=35.5,
        algorithm_name="Adaptive-DualPol-CFAR-Detector",
        ocean_clutter_stats={"clutter_mean_vh": -22.5},
    )
    assert res.total_vessels_detected == 1
    assert res.vessels[0].detection_id == "VESSEL_001"
    assert res.is_simulated_ground_truth is False


def test_oil_spill_polygon_contract():
    """Verify OilSpillPolygon validation with GeoJSON geometry."""
    spill = OilSpillPolygon(
        spill_id="SPILL_20261103_001",
        confidence=0.88,
        geometry={
            "type": "Polygon",
            "coordinates": [[[103.5, 1.2], [103.6, 1.2], [103.6, 1.3], [103.5, 1.3], [103.5, 1.2]]],
        },
        area_sq_km=4.75,
        detection_time=datetime.now(timezone.utc),
    )
    assert spill.area_sq_km == 4.75
    assert spill.confidence == 0.88


def test_dark_vessel_candidate_contract():
    """Verify DarkVesselCandidate model links detection with unmatched telemetry."""
    det = VesselDetection(
        detection_id="DET_DARK_001",
        confidence=0.91,
        bbox=(50.0, 100.0, 80.0, 140.0),
        location=GeoPoint(lat=1.45, lon=104.30),
    )
    candidate = DarkVesselCandidate(
        candidate_id="CAND_001",
        detection=det,
        is_dark=True,
        reasons=["No AIS broadcast found within 10km radius in +/- 30min window"],
    )
    assert candidate.is_dark is True
    assert len(candidate.reasons) == 1
    assert candidate.detection.detection_id == "DET_DARK_001"
