"""Unit tests for InvestigationRepository: atomic staging, SQLite cataloging, and dual-resource recovery."""

import json
import os
from pathlib import Path
import sqlite3
import time
import pytest

from backend.app.core.errors import StorageConflictError, StorageError
from backend.app.storage.repository import (
    InvestigationRepository,
    InvestigationStatus,
)


@pytest.fixture
def temp_repo(tmp_path: Path) -> InvestigationRepository:
    """Create an isolated InvestigationRepository instance using temporary paths."""
    db_file = tmp_path / "test_investigations.db"
    store_dir = tmp_path / "investigations"
    return InvestigationRepository(db_path=db_file, storage_base_dir=store_dir)


def test_repository_init_and_table_creation(temp_repo: InvestigationRepository):
    """Verify SQLite database initialization, table creation, and indexes."""
    conn = temp_repo._get_connection()
    cursor = conn.cursor()

    # Verify table existence
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='investigations';")
    assert cursor.fetchone() is not None

    # Verify indexes
    cursor.execute("SELECT name FROM sqlite_master WHERE type='index';")
    index_names = [row["name"] for row in cursor.fetchall()]
    assert "idx_investigations_created_at" in index_names
    assert "idx_investigations_scene_id" in index_names
    assert "idx_investigations_status" in index_names
    conn.close()


def test_create_staging_dir_and_cleanup(temp_repo: InvestigationRepository):
    """Verify temporary staging directory lifecycle and fail-safe cleanup."""
    inv_id = "INV_TEST_STAGING_001"
    staging_dir = temp_repo.create_staging_dir(inv_id)

    assert staging_dir.exists()
    assert staging_dir.name == f".staging_{inv_id}"

    # Write a test file in staging
    dummy_file = staging_dir / "test.txt"
    dummy_file.write_text("temporary staging content", encoding="utf-8")
    assert dummy_file.exists()

    # Cleanup staging directory
    temp_repo.cleanup_staging_dir(staging_dir)
    assert not staging_dir.exists()


def test_publish_investigation_success(temp_repo: InvestigationRepository):
    """Verify atomic promotion from staging to active storage and SQLite record insertion."""
    inv_id = "INV_TEST_PUBLISH_001"
    staging_dir = temp_repo.create_staging_dir(inv_id)

    # Populate required staging artifacts
    manifest = {
        "id": inv_id,
        "scene_id": "SYNTHETIC_S1_TEST_SCENE",
        "title": "Test Surveillance Mission",
        "status": InvestigationStatus.COMPLETED.value,
        "created_at": "2026-11-04T00:00:00Z",
        "summary": {"spills_count": 2, "vessels_count": 5},
    }
    (staging_dir / "investigation.json").write_text(json.dumps(manifest), encoding="utf-8")

    # Add a layer and image
    layers_dir = staging_dir / "layers"
    layers_dir.mkdir(parents=True)
    layer_data = {"type": "FeatureCollection", "features": []}
    (layers_dir / "all_detections.geojson").write_text(json.dumps(layer_data), encoding="utf-8")

    images_dir = staging_dir / "images"
    images_dir.mkdir(parents=True)
    (images_dir / "preview.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00dummy")

    # Publish investigation
    sqlite_record = {
        "id": inv_id,
        "scene_id": "SYNTHETIC_S1_TEST_SCENE",
        "title": "Test Surveillance Mission",
        "created_at": "2026-11-04T00:00:00Z",
        "status": InvestigationStatus.COMPLETED.value,
        "spills_count": 2,
        "vessels_count": 5,
        "dark_vessels_count": 1,
        "top_candidate_mmsi": 563001001,
        "top_candidate_name": "SYN_MT_OCEAN_PIONEER",
        "top_candidate_score": 88.5,
        "is_synthetic": 1,
    }

    published_id = temp_repo.publish_investigation(staging_dir, sqlite_record)
    assert published_id == inv_id

    # 1. Staging directory should be gone
    assert not staging_dir.exists()

    # 2. Target directory should exist
    target_dir = temp_repo.get_investigation_dir(inv_id)
    assert target_dir.exists()
    assert (target_dir / "investigation.json").exists()
    assert (target_dir / "layers" / "all_detections.geojson").exists()
    assert (target_dir / "images" / "preview.png").exists()

    # 3. SQLite record verification
    db_rec = temp_repo.get_investigation_record(inv_id)
    assert db_rec is not None
    assert db_rec["id"] == inv_id
    assert db_rec["scene_id"] == "SYNTHETIC_S1_TEST_SCENE"
    assert db_rec["status"] == "COMPLETED"
    assert db_rec["spills_count"] == 2
    assert db_rec["vessels_count"] == 5
    assert db_rec["top_candidate_mmsi"] == 563001001

    # 4. Retrieval helpers
    loaded_manifest = temp_repo.get_investigation_manifest(inv_id)
    assert loaded_manifest["title"] == "Test Surveillance Mission"

    loaded_layer = temp_repo.get_investigation_layer(inv_id, "all_detections")
    assert loaded_layer["type"] == "FeatureCollection"

    img_path = temp_repo.get_investigation_image_path(inv_id, "preview")
    assert img_path is not None
    assert img_path.exists()


def test_publish_investigation_missing_manifest_fails(temp_repo: InvestigationRepository):
    """Verify that publishing without required investigation.json raises StorageError and cleans staging."""
    inv_id = "INV_TEST_MISSING_MANIFEST"
    staging_dir = temp_repo.create_staging_dir(inv_id)
    # Staging has dummy files but no investigation.json
    (staging_dir / "dummy.txt").write_text("hello", encoding="utf-8")

    sqlite_record = {"id": inv_id, "scene_id": "SCENE_01"}

    with pytest.raises(StorageError) as exc_info:
        temp_repo.publish_investigation(staging_dir, sqlite_record)

    assert "missing or empty investigation.json" in str(exc_info.value)
    # Fail-safe cleanup: staging directory must be purged
    assert not staging_dir.exists()


def test_overwrite_protection(temp_repo: InvestigationRepository):
    """Verify that attempting to overwrite an existing investigation without overwrite=True raises StorageConflictError."""
    inv_id = "INV_TEST_OVERWRITE"

    # Step 1: Create initial investigation
    staging_1 = temp_repo.create_staging_dir(inv_id)
    (staging_1 / "investigation.json").write_text(json.dumps({"id": inv_id, "v": 1}), encoding="utf-8")
    temp_repo.publish_investigation(staging_1, {"id": inv_id, "scene_id": "SCENE_01", "title": "Original"})

    assert temp_repo.get_investigation_record(inv_id)["title"] == "Original"

    # Step 2: Attempt duplicate publish with overwrite=False
    staging_2 = temp_repo.create_staging_dir(inv_id)
    (staging_2 / "investigation.json").write_text(json.dumps({"id": inv_id, "v": 2}), encoding="utf-8")

    with pytest.raises(StorageConflictError) as exc_info:
        temp_repo.publish_investigation(staging_2, {"id": inv_id, "scene_id": "SCENE_01", "title": "Duplicate"}, overwrite=False)

    assert "already exists" in str(exc_info.value)
    # Duplicate staging folder must be cleaned up
    assert not staging_2.exists()
    # Original must remain intact
    assert temp_repo.get_investigation_record(inv_id)["title"] == "Original"

    # Step 3: Publish with overwrite=True should succeed
    staging_3 = temp_repo.create_staging_dir(inv_id)
    (staging_3 / "investigation.json").write_text(json.dumps({"id": inv_id, "v": 3}), encoding="utf-8")
    temp_repo.publish_investigation(staging_3, {"id": inv_id, "scene_id": "SCENE_01", "title": "Updated"}, overwrite=True)

    assert temp_repo.get_investigation_record(inv_id)["title"] == "Updated"


def test_dual_resource_recovery_on_sqlite_failure(temp_repo: InvestigationRepository, monkeypatch: pytest.MonkeyPatch):
    """Verify explicit rollback recovery: if SQLite commit fails after filesystem promotion,

    the target directory is removed so no orphaned directory remains without a DB record.
    """
    inv_id = "INV_TEST_RECOVERY_FAIL"
    staging_dir = temp_repo.create_staging_dir(inv_id)
    (staging_dir / "investigation.json").write_text(json.dumps({"id": inv_id}), encoding="utf-8")

    sqlite_record = {"id": inv_id, "scene_id": "SCENE_01"}

    original_get_conn = temp_repo._get_connection

    class FaultyConnection:
        def __init__(self, real_conn):
            self._real = real_conn

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            pass

        def execute(self, sql, *args, **kwargs):
            if "INSERT INTO investigations" in sql:
                raise sqlite3.OperationalError("Simulated disk I/O failure during SQLite commit")
            return self._real.execute(sql, *args, **kwargs)

        def close(self):
            self._real.close()

        def __getattr__(self, name):
            return getattr(self._real, name)

    def faulty_conn():
        return FaultyConnection(original_get_conn())

    monkeypatch.setattr(temp_repo, "_get_connection", faulty_conn)

    target_dir = temp_repo.get_investigation_dir(inv_id)

    with pytest.raises(StorageError) as exc_info:
        temp_repo.publish_investigation(staging_dir, sqlite_record)

    assert "SQLite database commit failed after filesystem promotion" in str(exc_info.value)

    # RECOVERY GUARANTEE: Target directory was purged to avoid orphaned state
    assert not target_dir.exists()
    assert not staging_dir.exists()


def test_record_failure(temp_repo: InvestigationRepository):
    """Verify that record_failure logs an entry with FAILED status and error message."""
    inv_id = "INV_FAILED_MISSION_001"
    temp_repo.record_failure(
        investigation_id=inv_id,
        scene_id="SYNTHETIC_S1_TEST",
        error_message="Numerical advection out of bounds",
    )

    rec = temp_repo.get_investigation_record(inv_id)
    assert rec is not None
    assert rec["id"] == inv_id
    assert rec["status"] == InvestigationStatus.FAILED.value
    assert rec["error_message"] == "Numerical advection out of bounds"


def test_list_investigations_filtering_and_pagination(temp_repo: InvestigationRepository):
    """Verify listing investigations with status, scene_id, limit, and offset."""
    for i in range(5):
        inv_id = f"INV_LIST_{i}"
        staging = temp_repo.create_staging_dir(inv_id)
        (staging / "investigation.json").write_text(json.dumps({"id": inv_id}), encoding="utf-8")
        status = InvestigationStatus.COMPLETED.value if i % 2 == 0 else InvestigationStatus.FAILED.value
        scene = "SCENE_A" if i < 3 else "SCENE_B"
        temp_repo.publish_investigation(staging, {
            "id": inv_id,
            "scene_id": scene,
            "title": f"Mission {i}",
            "status": status,
            "created_at": f"2026-11-04T00:0{i}:00Z",
        })

    # Total list
    all_invs = temp_repo.list_investigations(limit=10)
    assert len(all_invs) == 5

    # Filter by status
    completed = temp_repo.list_investigations(status="COMPLETED")
    assert len(completed) == 3

    failed = temp_repo.list_investigations(status="FAILED")
    assert len(failed) == 2

    # Filter by scene_id
    scene_a = temp_repo.list_investigations(scene_id="SCENE_A")
    assert len(scene_a) == 3

    # Pagination
    paged = temp_repo.list_investigations(limit=2, offset=2)
    assert len(paged) == 2


def test_cleanup_orphan_staging_dirs(temp_repo: InvestigationRepository):
    """Verify orphan staging directory scanner prunes aged staging directories."""
    orphan_dir = temp_repo.storage_base_dir / ".staging_ABANDONED_ORPHAN"
    orphan_dir.mkdir(parents=True, exist_ok=True)
    dummy = orphan_dir / "stale.json"
    dummy.write_text("stale", encoding="utf-8")

    # Artificially age the directory mtime by 2 hours
    old_time = time.time() - 7200
    os.utime(orphan_dir, (old_time, old_time))

    # Scanner with 1-hour threshold should prune it
    pruned_count = temp_repo.cleanup_orphan_staging_dirs(max_age_seconds=3600.0)
    assert pruned_count >= 1
    assert not orphan_dir.exists()


def test_delete_investigation(temp_repo: InvestigationRepository):
    """Verify cascading delete removes both database row and filesystem folder."""
    inv_id = "INV_DELETE_TARGET"
    staging = temp_repo.create_staging_dir(inv_id)
    (staging / "investigation.json").write_text(json.dumps({"id": inv_id}), encoding="utf-8")
    temp_repo.publish_investigation(staging, {"id": inv_id, "scene_id": "SCENE_01"})

    assert temp_repo.get_investigation_record(inv_id) is not None
    assert temp_repo.get_investigation_dir(inv_id).exists()

    # Perform delete
    deleted = temp_repo.delete_investigation(inv_id)
    assert deleted is True

    # Check both DB and folder are removed
    assert temp_repo.get_investigation_record(inv_id) is None
    assert not temp_repo.get_investigation_dir(inv_id).exists()

    # Deleting non-existent returns False
    assert temp_repo.delete_investigation("NON_EXISTENT") is False
