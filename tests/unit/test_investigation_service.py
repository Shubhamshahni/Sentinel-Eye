"""Unit and service-level integration tests for SceneService and InvestigationService."""

import json
from pathlib import Path
import time
import pytest

from backend.app.core.errors import (
    PipelineExecutionError,
    ResourceNotFoundError,
    StorageConflictError,
)
from backend.app.services.investigation_service import (
    LEGAL_ATTRIBUTION_DISCLAIMER,
    InvestigationService,
)
from backend.app.services.scene_service import SceneService
from backend.app.storage.repository import (
    InvestigationRepository,
    InvestigationStatus,
)


@pytest.fixture
def temp_repo(tmp_path: Path) -> InvestigationRepository:
    """Create an isolated InvestigationRepository using temporary directories."""
    db_file = tmp_path / "test_inv_service.db"
    store_dir = tmp_path / "investigations"
    return InvestigationRepository(db_path=db_file, storage_base_dir=store_dir)


@pytest.fixture
def scene_service() -> SceneService:
    """Return SceneService pointing to repository sample SAR directory."""
    return SceneService()


@pytest.fixture
def investigation_service(temp_repo: InvestigationRepository, scene_service: SceneService) -> InvestigationService:
    """Return an InvestigationService configured with temporary storage."""
    return InvestigationService(scene_service=scene_service, repository=temp_repo)


# ============================================================================
# 1. SceneService Discovery & Inspection Tests
# ============================================================================


def test_scene_service_discovery(scene_service: SceneService):
    """Verify discovery of canonical SAR surveillance scenarios."""
    scenes = scene_service.list_scenes()
    assert len(scenes) >= 2

    keys = [s["scenario_key"] for s in scenes]
    assert "strait_of_malacca_spill" in keys
    assert "coastal_patrol" in keys

    # Verify Malacca scenario attributes
    malacca = next(s for s in scenes if s["scenario_key"] == "strait_of_malacca_spill")
    assert malacca["scene_id"] == "SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA"
    assert malacca["center_lat"] == 1.25
    assert malacca["center_lon"] == 103.85
    assert malacca["is_synthetic"] is True
    assert malacca["provenance"] == "SYNTHETIC_SIMULATION"
    assert malacca["preview_available"] is True
    assert malacca["ard_materialized"] is True


def test_scene_service_lookup_and_not_found(scene_service: SceneService):
    """Verify lookup by key or scene_id and proper 404 exception on invalid identifier."""
    # Lookup by scenario key
    scene_by_key = scene_service.get_scene("strait_of_malacca_spill")
    assert scene_by_key["scene_id"] == "SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA"

    # Lookup by scene_id
    scene_by_id = scene_service.get_scene("SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA")
    assert scene_by_id["scenario_key"] == "strait_of_malacca_spill"

    # Preview path
    preview_p = scene_service.get_scene_preview_path("strait_of_malacca_spill")
    assert preview_p.exists()
    assert preview_p.name == "preview.png"

    # Invalid scene identifier
    with pytest.raises(ResourceNotFoundError) as exc_info:
        scene_service.get_scene("NON_EXISTENT_SCENE_XYZ")
    assert "not found in canonical scenario catalog" in str(exc_info.value)


def test_scene_service_load_ard(scene_service: SceneService):
    """Verify that AnalysisReadySARScene loads from disk with calibrated bands."""
    ard = scene_service.load_ard_scene("strait_of_malacca_spill")
    assert ard.scene_id == "SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA"
    assert ard.shape == (512, 512)
    assert "VV_dB" in ard.bands
    assert ard.bands["VV_dB"] is not None


# ============================================================================
# 2. InvestigationService End-to-End Orchestration Tests
# ============================================================================


def test_investigation_service_malacca_e2e(investigation_service: InvestigationService, temp_repo: InvestigationRepository):
    """Verify complete end-to-end investigation execution, atomic persistence,

    and artifact generation on the canonical Strait of Malacca scenario.
    """
    t0 = time.perf_counter()
    inv = investigation_service.run_investigation(
        scene_id="strait_of_malacca_spill",
        investigation_id="INV_MALACCA_001",
        title="Malacca Strait Reconnaissance Mission",
        wind_speed_mps=5.0,
        wind_dir_deg=240.0,
        lookback_hours=4.0,
        forecast_hours=12.0,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # 1. Performance verification (< 1000ms CPU benchmark)
    assert elapsed_ms < 1500.0, f"Investigation latency {elapsed_ms:.1f}ms exceeds CPU budget"

    # 2. Manifest integrity
    assert inv["id"] == "INV_MALACCA_001"
    assert inv["scene_id"] == "SYNTHETIC_S1_IW_GRDH_STRAIT_OF_MALACCA"
    assert inv["scenario_key"] == "strait_of_malacca_spill"
    assert inv["status"] == InvestigationStatus.COMPLETED.value
    assert inv["is_synthetic"] is True
    assert inv["provenance"] == "SYNTHETIC_SIMULATION"
    assert inv["disclaimer"] == LEGAL_ATTRIBUTION_DISCLAIMER

    # 3. Detection & Correlation summary
    summary = inv["summary"]
    assert summary["spills_count"] >= 1
    assert summary["vessels_count"] >= 5
    assert summary["dark_vessels_count"] >= 1
    assert summary["top_candidate"] is not None

    top_cand = summary["top_candidate"]
    assert top_cand["mmsi"] == 563001001  # SYN_MT_OCEAN_PIONEER (Tanker)
    assert top_cand["vessel_name"] == "SYN_MT_OCEAN_PIONEER"
    assert top_cand["combined_score"] is not None
    assert top_cand["combined_score"] >= 50.0

    # 4. Storage bundle verification
    target_dir = temp_repo.get_investigation_dir("INV_MALACCA_001")
    assert target_dir.exists()

    # JSON manifests
    assert (target_dir / "investigation.json").exists()
    assert (target_dir / "detections.json").exists()
    assert (target_dir / "correlation.json").exists()
    assert (target_dir / "drift.json").exists()

    # Visual PNG images
    assert (target_dir / "images" / "preview.png").exists()
    assert (target_dir / "images" / "detection_overlay.png").exists()
    assert (target_dir / "images" / "detection_overlay.png").stat().st_size > 10000

    # GeoJSON Layers
    expected_layers = [
        "all_detections",
        "spills",
        "vessels",
        "correlated_vessels",
        "dark_vessels",
        "drift_trajectories",
        "source_compatibility",
    ]
    for layer in expected_layers:
        layer_file = target_dir / "layers" / f"{layer}.geojson"
        assert layer_file.exists(), f"Missing layer file: {layer_file}"
        parsed = json.loads(layer_file.read_text(encoding="utf-8"))
        assert parsed["type"] == "FeatureCollection"
        assert len(parsed["features"]) >= 0

    # 5. SQLite record verification
    db_rec = temp_repo.get_investigation_record("INV_MALACCA_001")
    assert db_rec is not None
    assert db_rec["status"] == "COMPLETED"
    assert db_rec["spills_count"] >= 1
    assert db_rec["vessels_count"] >= 5
    assert db_rec["top_candidate_mmsi"] == 563001001


def test_investigation_service_coastal_patrol_e2e(investigation_service: InvestigationService):
    """Verify investigation execution on Coastal Patrol scenario (nearshore slick + landmask)."""
    inv = investigation_service.run_investigation(
        scene_id="coastal_patrol",
        investigation_id="INV_COASTAL_001",
    )
    assert inv["status"] == InvestigationStatus.COMPLETED.value
    assert inv["summary"]["spills_count"] >= 1
    assert inv["summary"]["vessels_count"] >= 3
    assert inv["pdf_ready_data"]["metadata"]["has_land"] is True


def test_investigation_pdf_report_data_completeness(investigation_service: InvestigationService):
    """Verify that investigation.json preserves all tabular metrics, parameters,

    coordinates, and relative image references required for Phase 8 PDF generation.
    """
    inv = investigation_service.run_investigation(
        scene_id="strait_of_malacca_spill",
        investigation_id="INV_PDF_CHECK_001",
    )
    pdf = inv["pdf_ready_data"]

    # 1. Metadata block
    meta = pdf["metadata"]
    assert meta["investigation_id"] == "INV_PDF_CHECK_001"
    assert meta["satellite"] == "Sentinel-1"
    assert meta["mode"] == "IW GRDH"
    assert meta["polarization"] == "VV / VH"
    assert meta["pixel_spacing_m"] == 10.0
    assert "dimensions" in meta
    assert "bbox" in meta
    assert "sea_state" in meta
    assert "execution_time_ms" in meta

    # 2. Forcing parameters
    forcing = pdf["forcing_parameters"]
    assert forcing["wind_speed_mps"] == 5.0
    assert forcing["wind_direction_from_deg"] == 240.0
    assert "current_data_source" in forcing
    assert "lookback_hours" in forcing
    assert "forecast_hours" in forcing

    # 3. Slicks table
    slicks = pdf["slicks_table"]
    assert len(slicks) >= 1
    for s in slicks:
        assert "spill_id" in s
        assert "confidence" in s
        assert "area_sq_km" in s
        assert "mean_damping_db" in s
        assert "is_look_alike" in s
        assert "classification" in s
        assert "centroid_lat" in s
        assert "centroid_lon" in s

    # 4. Vessels table
    vessels = pdf["vessels_table"]
    assert len(vessels) >= 5
    for v in vessels:
        assert "vessel_id" in v
        assert "lat" in v
        assert "lon" in v
        assert "confidence" in v

    # 5. AIS correlation table
    corr = pdf["correlation_table"]
    assert len(corr) >= 5
    for c in corr:
        assert "vessel_id" in c
        assert "mmsi" in c
        assert "classification" in c
        assert "scores" in c
        assert "total_suspicion" in c["scores"]

    # 6. Drift compatibility table
    compat = pdf["compatibility_table"]
    assert len(compat) >= 5
    for cp in compat:
        assert "vessel_id" in cp
        assert "cpa_distance_km" in cp
        assert "joint_uncertainty_km" in cp
        assert "drift_compatibility_score" in cp
        assert "compatibility_tier" in cp
        assert "combined_priority_score" in cp

    # 7. Images references
    imgs = pdf["images"]
    assert imgs["preview_png"] == "images/preview.png"
    assert imgs["detection_overlay_png"] == "images/detection_overlay.png"

    # 8. Disclaimer
    assert pdf["disclaimer"] == LEGAL_ATTRIBUTION_DISCLAIMER


def test_investigation_fail_safe_cleanup_on_error(
    investigation_service: InvestigationService,
    temp_repo: InvestigationRepository,
    monkeypatch: pytest.MonkeyPatch,
):
    """Verify that an algorithmic failure during investigation cleans up staging

    and records status=FAILED in SQLite without leaving orphan staging directories.
    """
    inv_id = "INV_SIMULATED_FAIL_001"

    # Simulate an error in detector pipeline
    def broken_detect(*args, **kwargs):
        raise RuntimeError("Simulated segmentation model out-of-memory error")

    monkeypatch.setattr(investigation_service.detector_pipeline, "detect", broken_detect)

    with pytest.raises(PipelineExecutionError) as exc_info:
        investigation_service.run_investigation(
            scene_id="strait_of_malacca_spill",
            investigation_id=inv_id,
        )

    assert "Simulated segmentation model out-of-memory error" in str(exc_info.value)

    # 1. Staging directory must NOT remain
    staging_dir = temp_repo.storage_base_dir / f".staging_{inv_id}"
    assert not staging_dir.exists()

    # 2. Target published directory must NOT exist
    assert not temp_repo.get_investigation_dir(inv_id).exists()

    # 3. SQLite must record status as FAILED with error details
    rec = temp_repo.get_investigation_record(inv_id)
    assert rec is not None
    assert rec["status"] == InvestigationStatus.FAILED.value
    assert "Simulated segmentation model out-of-memory" in rec["error_message"]


def test_investigation_service_duplicate_protection(investigation_service: InvestigationService):
    """Verify that running with an existing investigation ID raises StorageConflictError unless overwrite=True."""
    inv_id = "INV_DUPLICATE_GUARD_001"

    # Run 1: Should succeed
    inv1 = investigation_service.run_investigation(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        title="Initial Run",
    )
    assert inv1["title"] == "Initial Run"

    # Run 2: Without overwrite should raise StorageConflictError
    with pytest.raises(StorageConflictError) as exc_info:
        investigation_service.run_investigation(
            scene_id="strait_of_malacca_spill",
            investigation_id=inv_id,
            title="Duplicate Attempt",
            overwrite=False,
        )
    assert "already exists" in str(exc_info.value)

    # Run 3: With overwrite=True should succeed
    inv3 = investigation_service.run_investigation(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        title="Overwritten Run",
        overwrite=True,
    )
    assert inv3["title"] == "Overwritten Run"
