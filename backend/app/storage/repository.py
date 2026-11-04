"""Dual-layer investigation persistence store.

Manages:
1. SQLite catalog index (`data/investigations.db`) for instant querying, pagination, and status tracking.
2. File-based investigation bundles (`data/investigations/<id>/`) storing JSON manifests, GeoJSON layers, and visual PNG overlays.
3. Atomic staging protocol with fail-safe orphan cleanup.
4. Explicit recovery coordination between filesystem operations and SQLite transactions.
5. Overwrite conflict protection.
"""

from datetime import datetime, timezone
from enum import Enum
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple, Union

from backend.app.core.config import get_settings
from backend.app.core.errors import (
    ResourceNotFoundError,
    StorageConflictError,
    StorageError,
)
from backend.app.core.logging import get_logger

logger = get_logger("p_senti.backend.storage")


class InvestigationStatus(str, Enum):
    """Investigation execution and persistence lifecycle states."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class InvestigationRepository:
    """Repository managing investigation persistence, atomic staging, and SQLite cataloging."""

    def __init__(
        self,
        db_path: Optional[Path] = None,
        storage_base_dir: Optional[Path] = None,
    ) -> None:
        """Initialize the repository, configuring database and filesystem directories.

        Args:
            db_path: Custom path to SQLite database (defaults to settings.sqlite_db_path).
            storage_base_dir: Custom path to investigations directory (defaults to settings.investigations_path).
        """
        settings = get_settings()
        self.db_path = Path(db_path) if db_path else settings.sqlite_db_path
        self.storage_base_dir = Path(storage_base_dir) if storage_base_dir else settings.investigations_path

        # Ensure directory existence
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.storage_base_dir.mkdir(parents=True, exist_ok=True)

        self.init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Create and return an open SQLite connection with Row factory enabled."""
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        """Initialize SQLite database table and indexes for investigations."""
        conn = self._get_connection()
        try:
            with conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS investigations (
                        id TEXT PRIMARY KEY,
                        scene_id TEXT NOT NULL,
                        title TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        status TEXT NOT NULL CHECK(status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
                        spills_count INTEGER NOT NULL DEFAULT 0,
                        vessels_count INTEGER NOT NULL DEFAULT 0,
                        dark_vessels_count INTEGER NOT NULL DEFAULT 0,
                        top_candidate_mmsi INTEGER,
                        top_candidate_name TEXT,
                        top_candidate_score REAL,
                        is_synthetic INTEGER NOT NULL DEFAULT 1,
                        storage_dir TEXT NOT NULL,
                        error_message TEXT
                    );
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_investigations_created_at
                    ON investigations(created_at DESC);
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_investigations_scene_id
                    ON investigations(scene_id);
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_investigations_status
                    ON investigations(status);
                """)
        except sqlite3.Error as e:
            logger.error("Failed to initialize SQLite database at %s: %s", self.db_path, e)
            raise StorageError(f"Database initialization failed: {e}") from e
        finally:
            conn.close()

    # ------------------------------------------------------------------------
    # Staging & Atomic Publication Protocol
    # ------------------------------------------------------------------------

    def get_investigation_dir(self, investigation_id: str) -> Path:
        """Return the target published directory path for an investigation ID."""
        return self.storage_base_dir / investigation_id

    def create_staging_dir(self, investigation_id: str) -> Path:
        """Create and return an isolated temporary staging directory for an investigation.

        If a prior failed staging directory exists, it is cleaned up first.
        """
        staging_dir = self.storage_base_dir / f".staging_{investigation_id}"
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        staging_dir.mkdir(parents=True, exist_ok=True)
        return staging_dir

    def cleanup_staging_dir(self, staging_dir: Union[str, Path]) -> None:
        """Safely delete a temporary staging directory if it exists."""
        p = Path(staging_dir)
        if p.exists():
            try:
                shutil.rmtree(p, ignore_errors=True)
                logger.debug("Cleaned up temporary staging directory: %s", p)
            except Exception as e:
                logger.warning("Failed to remove staging directory %s: %s", p, e)

    def cleanup_orphan_staging_dirs(self, max_age_seconds: float = 3600.0) -> int:
        """Scan and prune leftover .staging_* directories.

        Args:
            max_age_seconds: Age in seconds after which a staging folder is considered abandoned.

        Returns:
            Count of cleaned up orphan directories.
        """
        pruned = 0
        now = time.time()
        if not self.storage_base_dir.exists():
            return 0

        for item in self.storage_base_dir.iterdir():
            if item.is_dir() and item.name.startswith(".staging_"):
                try:
                    mtime = item.stat().st_mtime
                    if (now - mtime) >= max_age_seconds:
                        shutil.rmtree(item, ignore_errors=True)
                        pruned += 1
                        logger.info("Pruned orphan staging directory: %s", item.name)
                except Exception as e:
                    logger.warning("Error checking orphan staging dir %s: %s", item.name, e)
        return pruned

    def publish_investigation(
        self,
        staging_dir: Union[str, Path],
        record: Dict[str, Any],
        overwrite: bool = False,
    ) -> str:
        """Atomically promote a staged investigation bundle into active storage and SQLite catalog.

        Explicit Recovery Protocol:
        1. Checks for ID duplication. If already exists and overwrite=False, raises StorageConflictError.
        2. Validates that the staging bundle contains the required investigation.json manifest.
        3. Promotes staging directory to active target directory using atomic filesystem rename (os.replace).
        4. Inserts / updates SQLite metadata record.
        5. If SQLite commit fails after directory rename, rolls back by deleting the promoted target directory,
           guaranteeing consistency across the two resources.

        Args:
            staging_dir: Path to the populated temporary staging directory.
            record: Dictionary of metadata fields matching SQLite schema.
            overwrite: If True, replaces existing investigation; if False, raises StorageConflictError.

        Returns:
            The investigation ID.

        Raises:
            StorageConflictError: If investigation exists and overwrite is False.
            StorageError: If validation, filesystem rename, or SQLite commit fails.
        """
        staging_p = Path(staging_dir)
        inv_id = str(record["id"])
        target_dir = self.get_investigation_dir(inv_id)

        # 1. Overwrite Protection: Check SQLite & Filesystem
        existing_rec = self.get_investigation_record(inv_id)
        if (existing_rec is not None or target_dir.exists()) and not overwrite:
            self.cleanup_staging_dir(staging_p)
            raise StorageConflictError(
                f"Investigation '{inv_id}' already exists. Overwrite is prohibited.",
                details={"investigation_id": inv_id},
            )

        # 2. Validation: Verify Required Manifest
        manifest_file = staging_p / "investigation.json"
        if not manifest_file.exists() or manifest_file.stat().st_size == 0:
            self.cleanup_staging_dir(staging_p)
            raise StorageError(
                f"Cannot publish investigation '{inv_id}': missing or empty investigation.json manifest",
                details={"staging_dir": str(staging_p)},
            )

        # 3. Step A: Atomic Filesystem Promotion
        backup_dir: Optional[Path] = None
        if target_dir.exists() and overwrite:
            # Move existing directory to temporary backup to allow atomic replacement
            backup_dir = self.storage_base_dir / f".backup_{inv_id}_{int(time.time())}"
            try:
                os.replace(target_dir, backup_dir)
            except Exception as e:
                self.cleanup_staging_dir(staging_p)
                raise StorageError(f"Failed to prepare existing directory for overwrite: {e}") from e

        try:
            os.replace(staging_p, target_dir)
        except Exception as fs_err:
            # Restore backup if promotion failed
            if backup_dir and backup_dir.exists():
                os.replace(backup_dir, target_dir)
            self.cleanup_staging_dir(staging_p)
            raise StorageError(f"Filesystem directory promotion failed for '{inv_id}': {fs_err}") from fs_err

        # Remove backup directory if promotion succeeded
        if backup_dir and backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)

        # 4. Step B: SQLite Metadata Commit with Dual-Resource Recovery
        conn = self._get_connection()
        try:
            with conn:
                conn.execute("""
                    INSERT INTO investigations (
                        id, scene_id, title, created_at, status, spills_count, vessels_count,
                        dark_vessels_count, top_candidate_mmsi, top_candidate_name,
                        top_candidate_score, is_synthetic, storage_dir, error_message
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        scene_id=excluded.scene_id,
                        title=excluded.title,
                        created_at=excluded.created_at,
                        status=excluded.status,
                        spills_count=excluded.spills_count,
                        vessels_count=excluded.vessels_count,
                        dark_vessels_count=excluded.dark_vessels_count,
                        top_candidate_mmsi=excluded.top_candidate_mmsi,
                        top_candidate_name=excluded.top_candidate_name,
                        top_candidate_score=excluded.top_candidate_score,
                        is_synthetic=excluded.is_synthetic,
                        storage_dir=excluded.storage_dir,
                        error_message=excluded.error_message;
                """, (
                    inv_id,
                    record["scene_id"],
                    record.get("title", f"Investigation {inv_id}"),
                    record.get("created_at", datetime.now(timezone.utc).isoformat()),
                    record.get("status", InvestigationStatus.COMPLETED.value),
                    int(record.get("spills_count", 0)),
                    int(record.get("vessels_count", 0)),
                    int(record.get("dark_vessels_count", 0)),
                    record.get("top_candidate_mmsi"),
                    record.get("top_candidate_name"),
                    record.get("top_candidate_score"),
                    1 if record.get("is_synthetic", True) else 0,
                    str(target_dir),
                    record.get("error_message"),
                ))
            logger.info("Successfully published investigation %s to %s", inv_id, target_dir)
        except Exception as db_err:
            # EXPLICIT ROLLBACK RECOVERY:
            # Filesystem was promoted, but SQLite commit failed!
            # Remove target directory to prevent orphaned filesystem state.
            if target_dir.exists():
                shutil.rmtree(target_dir, ignore_errors=True)
            logger.error("SQLite commit failed for %s. Rolled back filesystem promotion: %s", inv_id, db_err)
            raise StorageError(
                f"SQLite database commit failed after filesystem promotion for '{inv_id}': {db_err}"
            ) from db_err
        finally:
            conn.close()

        return inv_id

    def record_failure(
        self,
        investigation_id: str,
        scene_id: str,
        error_message: str,
        title: Optional[str] = None,
    ) -> None:
        """Record or update a failed investigation status entry in SQLite."""
        conn = self._get_connection()
        try:
            with conn:
                conn.execute("""
                    INSERT INTO investigations (
                        id, scene_id, title, created_at, status, spills_count, vessels_count,
                        dark_vessels_count, is_synthetic, storage_dir, error_message
                    ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, 1, '', ?)
                    ON CONFLICT(id) DO UPDATE SET
                        status=excluded.status,
                        error_message=excluded.error_message;
                """, (
                    investigation_id,
                    scene_id,
                    title or f"Failed Investigation {investigation_id}",
                    datetime.now(timezone.utc).isoformat(),
                    InvestigationStatus.FAILED.value,
                    error_message,
                ))
            logger.warning("Recorded FAILED status in SQLite for investigation %s: %s", investigation_id, error_message)
        except Exception as e:
            logger.error("Failed to record failure status in SQLite for %s: %s", investigation_id, e)
        finally:
            conn.close()

    # ------------------------------------------------------------------------
    # Query & Retrieval Operations
    # ------------------------------------------------------------------------

    def list_investigations(
        self,
        limit: int = 50,
        offset: int = 0,
        status: Optional[str] = None,
        scene_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List indexed investigations with filtering, ordering, and pagination.

        Returns:
            List of investigation summary dictionaries.
        """
        conn = self._get_connection()
        try:
            query = "SELECT * FROM investigations"
            params: List[Any] = []
            conditions: List[str] = []

            if status:
                conditions.append("status = ?")
                params.append(status.upper())
            if scene_id:
                conditions.append("scene_id = ?")
                params.append(scene_id)

            if conditions:
                query += " WHERE " + " AND ".join(conditions)

            query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
            params.extend([max(1, limit), max(0, offset)])

            cursor = conn.execute(query, params)
            rows = cursor.fetchall()

            results: List[Dict[str, Any]] = []
            for row in rows:
                results.append(dict(row))
            return results
        finally:
            conn.close()

    def count_investigations(
        self,
        status: Optional[str] = None,
        scene_id: Optional[str] = None,
    ) -> int:
        """Count total matching investigations in the SQLite catalog."""
        conn = self._get_connection()
        try:
            query = "SELECT COUNT(*) FROM investigations"
            params: List[Any] = []
            conditions: List[str] = []

            if status:
                conditions.append("status = ?")
                params.append(status.upper())
            if scene_id:
                conditions.append("scene_id = ?")
                params.append(scene_id)

            if conditions:
                query += " WHERE " + " AND ".join(conditions)

            cursor = conn.execute(query, params)
            row = cursor.fetchone()
            return row[0] if row else 0
        finally:
            conn.close()

    def get_investigation_record(self, investigation_id: str) -> Optional[Dict[str, Any]]:
        """Fetch the SQLite catalog record for a specific investigation."""
        conn = self._get_connection()
        try:
            cursor = conn.execute("SELECT * FROM investigations WHERE id = ?", (investigation_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_investigation_manifest(self, investigation_id: str) -> Optional[Dict[str, Any]]:
        """Load and return the parsed investigation.json manifest."""
        inv_dir = self.get_investigation_dir(investigation_id)
        manifest_file = inv_dir / "investigation.json"
        if not manifest_file.exists():
            return None

        try:
            return json.loads(manifest_file.read_text(encoding="utf-8"))
        except Exception as e:
            logger.error("Error reading manifest for %s: %s", investigation_id, e)
            raise StorageError(f"Corrupted investigation manifest for '{investigation_id}': {e}") from e

    def get_investigation_layer(self, investigation_id: str, layer_name: str) -> Optional[Dict[str, Any]]:
        """Load and return a specific GeoJSON layer from the investigation bundle."""
        inv_dir = self.get_investigation_dir(investigation_id)
        layer_file = inv_dir / "layers" / f"{layer_name}.geojson"
        if not layer_file.exists():
            return None

        try:
            return json.loads(layer_file.read_text(encoding="utf-8"))
        except Exception as e:
            logger.error("Error reading layer %s for %s: %s", layer_name, investigation_id, e)
            raise StorageError(f"Corrupted GeoJSON layer '{layer_name}' for '{investigation_id}': {e}") from e

    def get_investigation_image_path(self, investigation_id: str, image_name: str) -> Optional[Path]:
        """Return the filesystem path to a stored preview or overlay PNG image."""
        inv_dir = self.get_investigation_dir(investigation_id)
        # Normalize image name extension
        if not image_name.endswith(".png"):
            image_name += ".png"

        image_path = inv_dir / "images" / image_name
        return image_path if image_path.exists() else None

    def get_investigation_pdf_path(self, investigation_id: str) -> Optional[Path]:
        """Return the filesystem path to a generated PDF evidence report if present."""
        inv_dir = self.get_investigation_dir(investigation_id)
        pdf_path = inv_dir / "report.pdf"
        return pdf_path if pdf_path.exists() else None

    def save_investigation_pdf(self, investigation_id: str, pdf_bytes: bytes) -> Path:
        """Safely save a generated PDF evidence report to the investigation bundle using atomic replace.

        Args:
            investigation_id: Unique investigation identifier.
            pdf_bytes: Raw binary PDF bytes to persist.

        Returns:
            Path to the saved report.pdf file.
        """
        inv_dir = self.get_investigation_dir(investigation_id)
        if not inv_dir.exists():
            raise StorageError(f"Cannot save PDF report for non-existent investigation '{investigation_id}'.")

        pdf_path = inv_dir / "report.pdf"
        tmp_path = inv_dir / f".tmp_{investigation_id}.pdf"
        try:
            tmp_path.write_bytes(pdf_bytes)
            tmp_path.replace(pdf_path)
            return pdf_path
        except Exception as e:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            logger.error("Failed to write PDF report for %s: %s", investigation_id, e)
            raise StorageError(f"Failed to persist PDF report: {e}") from e

    def delete_investigation(self, investigation_id: str) -> bool:
        """Cascading delete: remove both SQLite database record and filesystem bundle.

        Returns:
            True if an existing record or directory was removed, False if not found.
        """
        record = self.get_investigation_record(investigation_id)
        inv_dir = self.get_investigation_dir(investigation_id)

        if record is None and not inv_dir.exists():
            return False

        # 1. Delete SQLite record
        conn = self._get_connection()
        try:
            with conn:
                conn.execute("DELETE FROM investigations WHERE id = ?", (investigation_id,))
        finally:
            conn.close()

        # 2. Delete filesystem directory
        if inv_dir.exists():
            shutil.rmtree(inv_dir, ignore_errors=True)

        logger.info("Deleted investigation %s and purged storage directory %s", investigation_id, inv_dir)
        return True
