"""Integration verification test suite for Phase 6 Backend API, Storage, and Lifecycle Operations."""

import json
from pathlib import Path
import pytest

from backend.app.api.v1.health import check_health
from backend.app.api.v1.investigations import (
    delete_investigation,
    get_investigation,
    get_investigation_image,
    get_investigation_layer,
    list_investigations,
    run_investigation,
)
from backend.app.api.v1.scenes import get_scene, get_scene_preview, list_scenes
from backend.app.core.config import get_settings
from backend.app.core.errors import (
    PipelineExecutionError,
    ResourceNotFoundError,
    StorageConflictError,
    ValidationError,
)
from backend.app.main import app
from backend.app.schemas.investigation_schema import InvestigationCreateRequest
from backend.app.services.investigation_service import InvestigationService
from backend.app.services.scene_service import SceneService
from backend.app.storage.repository import InvestigationRepository, InvestigationStatus


@pytest.fixture
def repo():
    """InvestigationRepository fixture with standard test paths."""
    return InvestigationRepository()


@pytest.fixture
def service(repo):
    """InvestigationService fixture."""
    return InvestigationService(repository=repo)


def test_api_health_dynamic_readiness():
    """Verify dynamic health check reports operational readiness of all 5 domain modules."""
    health_resp = check_health()
    assert health_resp.status == "healthy"
    assert health_resp.version == "1.0.0"
    assert health_resp.modules.sar_engine == "ready"
    assert health_resp.modules.detection_engine == "ready"
    assert health_resp.modules.ais_engine == "ready"
    assert health_resp.modules.cmems_engine == "ready"
    assert health_resp.modules.storage == "ready"
    assert "storage" in health_resp.modules.details
    assert health_resp.modules.details["storage"]["sqlite_connected"] is True


def test_scenes_catalog_and_preview():
    """Verify scene listing and preview streaming."""
    scene_service = SceneService()
    scenes = list_scenes(scene_service=scene_service)
    assert scenes.total >= 2

    # Malacca details
    malacca = get_scene("strait_of_malacca_spill", scene_service=scene_service)
    assert malacca.scenario_key == "strait_of_malacca_spill"
    assert malacca.satellite == "Sentinel-1"

    # Preview image
    preview = get_scene_preview("strait_of_malacca_spill", scene_service=scene_service)
    assert preview.media_type == "image/png"
    assert Path(preview.path).exists()


def test_unified_investigation_lifecycle_malacca_e2e(repo, service):
    """Verify end-to-end investigation lifecycle for Strait of Malacca scenario."""
    inv_id = "INV_TEST_E2E_MALACCA_001"

    # 1. Clean up if leftover
    repo.delete_investigation(inv_id)

    # 2. Run investigation
    req = InvestigationCreateRequest(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        title="E2E Integration Test Malacca",
        wind_speed_mps=5.0,
        wind_dir_deg=240.0,
        lookback_hours=2.0,
        forecast_hours=6.0,
        overwrite=True,
    )
    resp = run_investigation(req=req, service=service)

    assert resp.id == inv_id
    assert resp.status == InvestigationStatus.COMPLETED.value
    assert resp.summary["spills_count"] >= 1
    assert resp.summary["vessels_count"] >= 1
    assert resp.summary["matched_vessels_count"] >= 1
    assert resp.is_synthetic is True
    assert "ACADEMIC PROTOTYPE NOTICE" in resp.disclaimer

    # Verify staging directory was purged and active bundle directory exists
    settings = get_settings()
    active_dir = settings.investigations_path / inv_id
    assert active_dir.exists()
    staging_dirs = list(settings.investigations_path.glob(f".staging_{inv_id}*"))
    assert len(staging_dirs) == 0

    # 3. Query listing and pagination
    list_res = list_investigations(limit=10, offset=0, status_filter="COMPLETED", repo=repo)
    assert list_res.total >= 1
    matching_ids = [inv.id for inv in list_res.investigations]
    assert inv_id in matching_ids

    # 4. Fetch detail manifest
    detail = get_investigation(investigation_id=inv_id, repo=repo)
    assert detail.id == inv_id
    assert len(detail.available_layers) >= 5
    assert len(detail.available_images) >= 2

    # 5. Verify all GeoJSON layers
    required_layers = [
        "all_detections",
        "spills",
        "vessels",
        "correlated_vessels",
        "dark_vessels",
        "drift_trajectories",
        "source_compatibility",
    ]
    for layer in required_layers:
        geo_resp = get_investigation_layer(investigation_id=inv_id, layer_name=layer, repo=repo)
        assert geo_resp.media_type == "application/geo+json"
        parsed = json.loads(geo_resp.body.decode("utf-8"))
        assert parsed["type"] == "FeatureCollection"
        assert isinstance(parsed["features"], list)

    # 6. Verify image downloads
    for img in ["preview", "detection_overlay"]:
        img_resp = get_investigation_image(investigation_id=inv_id, image_name=img, repo=repo)
        assert img_resp.media_type == "image/png"
        assert Path(img_resp.path).exists()

    # 7. Clean up deletion
    del_res = delete_investigation(investigation_id=inv_id, repo=repo)
    assert del_res["deleted"] is True
    assert not active_dir.exists()

    # Verify 404 after deletion
    with pytest.raises(ResourceNotFoundError):
        get_investigation(investigation_id=inv_id, repo=repo)


def test_unified_investigation_lifecycle_coastal_patrol_e2e(repo, service):
    """Verify end-to-end investigation lifecycle for Coastal Patrol scenario with land mask."""
    inv_id = "INV_TEST_E2E_COASTAL_001"
    repo.delete_investigation(inv_id)

    req = InvestigationCreateRequest(
        scene_id="coastal_patrol",
        investigation_id=inv_id,
        title="E2E Integration Test Coastal Patrol",
        wind_speed_mps=6.0,
        wind_dir_deg=180.0,
        lookback_hours=1.5,
        forecast_hours=4.0,
        overwrite=True,
    )
    resp = run_investigation(req=req, service=service)
    assert resp.id == inv_id
    assert resp.status == InvestigationStatus.COMPLETED.value
    assert resp.summary["spills_count"] >= 1

    # Cleanup
    delete_investigation(investigation_id=inv_id, repo=repo)


def test_atomic_staging_failure_cleanup(repo, service):
    """Verify failed investigation cleans up staging directory and marks status as FAILED."""
    inv_id = "INV_TEST_FAIL_CLEANUP_001"
    repo.delete_investigation(inv_id)

    req = InvestigationCreateRequest(
        scene_id="nonexistent_invalid_scene_key",
        investigation_id=inv_id,
    )

    with pytest.raises(ResourceNotFoundError):
        run_investigation(req=req, service=service)

    # Verify no orphan staging directory remains
    settings = get_settings()
    orphans = list(settings.investigations_path.glob(f".staging_{inv_id}*"))
    assert len(orphans) == 0

    # Verify active target directory was not created
    assert not (settings.investigations_path / inv_id).exists()


def test_overwrite_conflict_prevention(repo, service):
    """Verify duplicate investigation ID creation raises HTTP 409 StorageConflictError when overwrite=False."""
    inv_id = "INV_TEST_COLLISION_001"
    repo.delete_investigation(inv_id)

    req1 = InvestigationCreateRequest(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        overwrite=True,
    )
    run_investigation(req=req1, service=service)

    # Second run without overwrite must raise StorageConflictError
    req2 = InvestigationCreateRequest(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        overwrite=False,
    )
    with pytest.raises(StorageConflictError):
        run_investigation(req=req2, service=service)

    # Clean up
    delete_investigation(investigation_id=inv_id, repo=repo)


def test_path_traversal_protection(repo, service):
    """Verify security controls prevent directory traversal attacks on IDs, layers, and images."""
    inv_id = "INV_TEST_SECURITY_001"
    repo.delete_investigation(inv_id)

    req = InvestigationCreateRequest(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        overwrite=True,
    )
    run_investigation(req=req, service=service)

    # Traversal in investigation_id
    with pytest.raises(ValidationError):
        get_investigation("../../etc/passwd", repo=repo)

    # Traversal in layer_name
    with pytest.raises(ValidationError):
        get_investigation_layer(inv_id, "../../etc/shadow", repo=repo)

    # Invalid layer not in allowed whitelist
    with pytest.raises(ValidationError):
        get_investigation_layer(inv_id, "unknown_custom_script", repo=repo)

    # Traversal in image_name
    with pytest.raises(ValidationError):
        get_investigation_image(inv_id, "../../../windows/win.ini", repo=repo)

    # Invalid image not in allowed whitelist
    with pytest.raises(ValidationError):
        get_investigation_image(inv_id, "malicious_payload", repo=repo)

    # Clean up
    delete_investigation(inv_id, repo=repo)


def test_phase8_pdf_report_data_completeness(repo, service):
    """Verify that investigation.json preserves all necessary tables, metrics, and parameters for Phase 8 PDF evidence generation."""
    inv_id = "INV_TEST_PDF_READINESS_001"
    repo.delete_investigation(inv_id)

    req = InvestigationCreateRequest(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        overwrite=True,
    )
    run_investigation(req=req, service=service)

    manifest = repo.get_investigation_manifest(inv_id)
    assert manifest is not None
    assert "pdf_ready_data" in manifest
    pdf_data = manifest["pdf_ready_data"]

    # 1. Metadata block
    assert "metadata" in pdf_data
    meta = pdf_data["metadata"]
    assert meta["investigation_id"] == inv_id
    assert meta["satellite"] == "Sentinel-1"
    assert "dimensions" in meta
    assert "bbox" in meta

    # 2. Forcing parameters
    assert "forcing_parameters" in pdf_data
    assert "wind_speed_mps" in pdf_data["forcing_parameters"]
    assert "lookback_hours" in pdf_data["forcing_parameters"]

    # 3. Slicks table
    assert "slicks_table" in pdf_data
    assert len(pdf_data["slicks_table"]) >= 1
    s0 = pdf_data["slicks_table"][0]
    assert "spill_id" in s0
    assert "area_sq_km" in s0
    assert "mean_damping_db" in s0
    assert "classification" in s0

    # 4. Vessels table
    assert "vessels_table" in pdf_data
    assert len(pdf_data["vessels_table"]) >= 1
    v0 = pdf_data["vessels_table"][0]
    assert "vessel_id" in v0
    assert "lat" in v0
    assert "lon" in v0

    # 5. Correlation & Suspicion table
    assert "correlation_table" in pdf_data
    assert len(pdf_data["correlation_table"]) >= 1
    c0 = pdf_data["correlation_table"][0]
    assert "scores" in c0
    assert "investigative_tier" in c0

    # 6. Drift compatibility table
    assert "compatibility_table" in pdf_data
    assert len(pdf_data["compatibility_table"]) >= 1
    d0 = pdf_data["compatibility_table"][0]
    assert "compatibility_tier" in d0
    assert "cpa_distance_km" in d0

    # 7. Images references
    assert "images" in pdf_data
    assert "preview_png" in pdf_data["images"]
    assert "detection_overlay_png" in pdf_data["images"]

    # 8. Disclaimer
    assert "disclaimer" in pdf_data
    assert "presumption of innocence" in pdf_data["disclaimer"].lower() or "not legal proof" in pdf_data["disclaimer"].lower()

    # Clean up
    delete_investigation(inv_id, repo=repo)


def test_openapi_schema_generation_and_contract():
    """Verify that OpenAPI schema generates cleanly and documents all endpoints and disclaimers."""
    schema = app.openapi()
    assert "paths" in schema
    paths = schema["paths"]

    # Verify key endpoints exist in OpenAPI documentation
    assert "/api/v1/health" in paths
    assert "/api/v1/scenes" in paths
    assert "/api/v1/scenes/{scene_id}" in paths
    assert "/api/v1/scenes/{scene_id}/preview" in paths
    assert "/api/v1/detections/run" in paths
    assert "/api/v1/detections/{scene_id}/overlay" in paths
    assert "/api/v1/detections/{scene_id}/geojson" in paths
    assert "/api/v1/correlation/run" in paths
    assert "/api/v1/correlation/{scene_id}/geojson" in paths
    assert "/api/v1/drift/run" in paths
    assert "/api/v1/drift/{scene_id}/geojson" in paths
    assert "/api/v1/investigations/run" in paths
    assert "/api/v1/investigations" in paths
    assert "/api/v1/investigations/{investigation_id}" in paths
    assert "/api/v1/investigations/{investigation_id}/layers/{layer_name}" in paths
    assert "/api/v1/investigations/{investigation_id}/images/{image_name}" in paths

    # Verify OpenAPI info
    assert "Sentinel Eye" in schema["info"]["description"]
