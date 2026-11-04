"""Unit test suite for ReportLab PDF Evidence Dossier Generation Service."""

import base64
import json
from pathlib import Path
import re
import zlib
import pytest

from backend.app.services.pdf_report_service import PdfReportService


@pytest.fixture
def pdf_service() -> PdfReportService:
    """Fixture providing initialized PdfReportService."""
    return PdfReportService()


@pytest.fixture
def malacca_manifest_and_dir() -> tuple[dict, Path]:
    """Fixture loading canonical Malacca Strait investigation manifest and directory."""
    inv_dir = Path("data/investigations/INV_20261104_045047_D88DE8")
    manifest_file = inv_dir / "investigation.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    return manifest, inv_dir


def _extract_decompressed_text_streams(pdf_bytes: bytes) -> bytes:
    """Helper to extract and decompress all ASCII85+Flate encoded text streams from PDF."""
    streams = re.findall(rb"stream\r?\n(.*?)~>endstream", pdf_bytes, re.DOTALL)
    decompressed = []
    for s in streams:
        try:
            raw = s.strip()
            decoded = base64.a85decode(raw + b"~>", adobe=True)
            decompressed.append(zlib.decompress(decoded))
        except Exception:
            pass
    return b"\n".join(decompressed)


def test_pdf_generation_populated_scenario(
    pdf_service: PdfReportService,
    malacca_manifest_and_dir: tuple[dict, Path],
):
    """Verify PDF compilation for populated Malacca scenario with slicks, vessels, and images."""
    manifest, inv_dir = malacca_manifest_and_dir
    pdf_bytes = pdf_service.generate_pdf(manifest, investigation_dir=inv_dir)

    # 1. Header & Magic Bytes
    assert pdf_bytes.startswith(b"%PDF-1.")
    assert len(pdf_bytes) > 50_000, f"Expected size > 50 KB, got {len(pdf_bytes)}"

    # 2. Page Count Verification (3 Pages)
    page_matches = re.findall(rb"/Type\s*/Page\b", pdf_bytes)
    assert len(page_matches) == 3, f"Expected 3 pages, found {len(page_matches)}"

    # 3. Text & Metric Fidelity
    all_text = _extract_decompressed_text_streams(pdf_bytes)
    assert b"SENTINEL EYE" in all_text
    assert b"SYNTHETIC SIMULATION" in all_text
    assert b"PRESUMPTION OF INNOCENCE" in all_text
    assert b"PIONEER" in all_text or b"VESSEL_002" in all_text
    assert b"SPILL_001" in all_text
    assert b"ACADEMIC DEMONSTRATION" in all_text


def test_pdf_generation_zero_spill_scenario(pdf_service: PdfReportService):
    """Verify graceful handling and formatting for a clean-sea / zero-slick scenario."""
    clean_manifest = {
        "id": "INV_CLEAN_PATROL_TEST",
        "scene_id": "SYNTHETIC_S1_COASTAL_PATROL",
        "scenario_key": "coastal_patrol",
        "title": "Coastal Patrol Clean Sea Test",
        "created_at": "2026-11-04T05:00:00+00:00",
        "status": "COMPLETED",
        "execution_time_ms": 185.0,
        "summary": {
            "spills_count": 0,
            "total_spill_area_sq_km": 0.0,
            "vessels_count": 4,
            "matched_vessels_count": 3,
            "dark_vessels_count": 1,
            "top_candidate": None,
        },
        "pdf_ready_data": {
            "metadata": {
                "investigation_id": "INV_CLEAN_PATROL_TEST",
                "scene_id": "SYNTHETIC_S1_COASTAL_PATROL",
                "scenario_name": "Coastal Patrol Tactical Interdiction",
                "acquisition_time": "2026-11-04T05:00:00+00:00",
                "satellite": "Sentinel-1",
                "mode": "IW GRDH",
                "polarization": "VV / VH",
                "pixel_spacing_m": 10.0,
                "dimensions": [512, 512],
                "bbox": {"min_lat": 1.1, "min_lon": 103.5, "max_lat": 1.3, "max_lon": 103.7},
                "sea_state": "moderate",
                "has_land": True,
                "execution_time_ms": 185.0,
            },
            "forcing_parameters": {
                "wind_speed_mps": 6.0,
                "wind_direction_from_deg": 180.0,
                "current_data_source": "SYNTHETIC_OFFLINE_FALLBACK",
                "lookback_hours": 4.0,
                "forecast_hours": 12.0,
            },
            "slicks_table": [],
            "vessels_table": [],
            "correlation_table": [],
            "compatibility_table": [],
            "top_candidate": None,
            "images": {},
            "disclaimer": "Standard presumption of innocence disclaimer.",
        },
    }

    pdf_bytes = pdf_service.generate_pdf(clean_manifest)
    assert pdf_bytes.startswith(b"%PDF-1.")
    assert len(pdf_bytes) > 5_000

    all_text = _extract_decompressed_text_streams(pdf_bytes)
    assert b"No oil slicks or radar damping anomalies were detected" in all_text
    assert b"Clean ocean sector verified" in all_text
    assert b"PRESUMPTION OF INNOCENCE" in all_text


def test_pdf_generation_missing_images_graceful_fallback(
    pdf_service: PdfReportService,
    malacca_manifest_and_dir: tuple[dict, Path],
    tmp_path: Path,
):
    """Verify that nonexistent or empty image directories produce fallback placeholders without crashing."""
    manifest, _ = malacca_manifest_and_dir
    # Pass an empty temporary directory with no image files
    pdf_bytes = pdf_service.generate_pdf(manifest, investigation_dir=tmp_path)

    assert pdf_bytes.startswith(b"%PDF-1.")
    assert len(pdf_bytes) > 10_000

    all_text = _extract_decompressed_text_streams(pdf_bytes)
    assert b"preview.png not materialized" in all_text or b"Figure 1" in all_text
    assert b"detection_overlay.png not materialized" in all_text or b"Figure 2" in all_text
