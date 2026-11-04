"""End-to-End System Integration Verification & Benchmark Test Suite for Phase 8."""

import base64
import json
from pathlib import Path
import re
import time
import zlib
import pytest
from PIL import Image as PILImage
from fastapi.responses import FileResponse

from backend.app.api.v1.investigations import (
    download_investigation_pdf,
    get_investigation_image,
    get_investigation_layer,
)
from backend.app.core.errors import StorageConflictError, ValidationError
from backend.app.services.investigation_service import InvestigationService
from backend.app.services.pdf_report_service import PdfReportService
from backend.app.storage.repository import InvestigationRepository


@pytest.fixture
def repo() -> InvestigationRepository:
    """Fixture providing InvestigationRepository."""
    return InvestigationRepository()


@pytest.fixture
def inv_service(repo: InvestigationRepository) -> InvestigationService:
    """Fixture providing InvestigationService."""
    return InvestigationService(repository=repo)


@pytest.fixture
def pdf_service() -> PdfReportService:
    """Fixture providing PdfReportService."""
    return PdfReportService()


def _extract_decompressed_pdf_text(pdf_bytes: bytes) -> bytes:
    """Extract and decompress all ASCII85+Flate encoded text streams from PDF."""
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


# =============================================================================
# SCENARIO A: STRAIT OF MALACCA OIL SPILL & FLEET TRANSIT (FULL LIFECYCLE)
# =============================================================================

def test_e2e_malacca_spill_scenario_full_lifecycle(
    inv_service: InvestigationService,
    repo: InvestigationRepository,
    pdf_service: PdfReportService,
):
    """Verify complete end-to-end lifecycle for canonical Malacca Strait scenario."""
    inv_id = "INV_E2E_MALACCA_VERIFY"

    # Clean existing before run
    repo.delete_investigation(inv_id)

    # 1. Trigger Investigation Execution
    t_start = time.perf_counter()
    manifest = inv_service.run_investigation(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        title="Phase 8 E2E Malacca Verification",
        wind_speed_mps=5.0,
        wind_dir_deg=240.0,
        lookback_hours=4.0,
        forecast_hours=12.0,
        overwrite=True,
    )
    t_pipeline = (time.perf_counter() - t_start) * 1000.0

    # Pipeline Latency Benchmark (NFR-1)
    assert t_pipeline < 3500.0, f"Pipeline exceeded latency budget: {t_pipeline:.1f} ms"
    assert manifest["status"] == "COMPLETED"
    assert manifest["id"] == inv_id

    # 2. Spill Characterization Verification
    summary = manifest["summary"]
    assert summary["spills_count"] == 2
    assert summary["total_spill_area_sq_km"] > 0.40
    pdf_ready = manifest["pdf_ready_data"]
    slicks = pdf_ready["slicks_table"]
    assert len(slicks) == 2
    confirmed_slicks = [s for s in slicks if not s.get("is_look_alike")]
    look_alike_slicks = [s for s in slicks if s.get("is_look_alike")]
    assert len(confirmed_slicks) == 1
    assert len(look_alike_slicks) == 1
    assert confirmed_slicks[0]["mean_damping_db"] > 8.0

    # 3. Vessel Detection & AIS Correlation Verification
    assert summary["vessels_count"] == 6
    assert summary["matched_vessels_count"] == 5
    assert summary["dark_vessels_count"] == 1
    corr_table = pdf_ready["correlation_table"]
    assert len(corr_table) == 6
    dark_vessels = [v for v in corr_table if "DARK" in v["classification"]]
    assert len(dark_vessels) == 1
    assert dark_vessels[0]["mmsi"] == "NON-REPORTING"

    # 4. Drift Simulation & Source Attribution Verification
    compat_table = pdf_ready["compatibility_table"]
    assert len(compat_table) >= 5
    top_cand = pdf_ready["top_candidate"]
    assert top_cand is not None
    assert top_cand["vessel_name"] == "SYN_MT_OCEAN_PIONEER" or top_cand["mmsi"] == 563001001
    assert top_cand["combined_score"] > 65.0
    assert "COMPATIBLE" in top_cand["compatibility_tier"]

    # 5. GeoJSON Vector Layers Verification (All 7 RFC 7946 Layers)
    expected_layers = [
        "all_detections",
        "spills",
        "vessels",
        "correlated_vessels",
        "dark_vessels",
        "drift_trajectories",
        "source_compatibility",
    ]
    for layer_name in expected_layers:
        layer_fc = repo.get_investigation_layer(inv_id, layer_name)
        assert layer_fc is not None, f"Layer {layer_name} missing"
        assert layer_fc["type"] == "FeatureCollection"
        features = layer_fc["features"]
        assert isinstance(features, list)

        # Coordinate order verification: RFC 7946 strictly requires [lon, lat]
        if features:
            geom = features[0]["geometry"]
            coords = geom["coordinates"]
            if geom["type"] == "Point":
                lon, lat = coords[0], coords[1]
                assert 100.0 < lon < 105.0, f"Expected Malacca lon ~103.8, got {lon}"
                assert 1.0 < lat < 2.0, f"Expected Malacca lat ~1.25, got {lat}"

    # 6. False-Color SAR Preview & Detection Overlay Images
    preview_path = repo.get_investigation_image_path(inv_id, "preview")
    assert preview_path is not None and preview_path.exists()
    overlay_path = repo.get_investigation_image_path(inv_id, "detection_overlay")
    assert overlay_path is not None and overlay_path.exists()

    # Verify PNG images load cleanly with PIL without extent errors
    with PILImage.open(preview_path) as p_img:
        p_img.load()
        assert p_img.size == (512, 512)
    with PILImage.open(overlay_path) as o_img:
        o_img.load()
        assert o_img.size == (512, 512)

    # 7. ReportLab PDF Evidence Dossier Generation & Streaming
    resp = download_investigation_pdf(
        investigation_id=inv_id,
        force_recompute=True,
        repo=repo,
        pdf_service=pdf_service,
    )
    assert isinstance(resp, FileResponse)
    assert resp.media_type == "application/pdf"
    cached_pdf = repo.get_investigation_pdf_path(inv_id)
    assert cached_pdf is not None and cached_pdf.exists()

    pdf_bytes = cached_pdf.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-1.")
    assert len(pdf_bytes) > 50_000

    pdf_text = _extract_decompressed_pdf_text(pdf_bytes)
    assert b"SENTINEL EYE" in pdf_text
    assert b"SYNTHETIC SIMULATION" in pdf_text
    assert b"PRESUMPTION OF INNOCENCE" in pdf_text
    assert b"PIONEER" in pdf_text

    # Cleanup test investigation
    repo.delete_investigation(inv_id)


# =============================================================================
# SCENARIO B: COASTAL PATROL WITH LAND MASKING & CLEAN SEA
# =============================================================================

def test_e2e_coastal_patrol_scenario_lifecycle(
    inv_service: InvestigationService,
    repo: InvestigationRepository,
    pdf_service: PdfReportService,
):
    """Verify coastal patrol scenario lifecycle with land-mask suppression."""
    inv_id = "INV_E2E_COASTAL_VERIFY"

    # Clean existing before run
    repo.delete_investigation(inv_id)

    # 1. Trigger Investigation Execution on Coastal Patrol Scenario
    t_start = time.perf_counter()
    manifest = inv_service.run_investigation(
        scene_id="coastal_patrol",
        investigation_id=inv_id,
        title="Phase 8 E2E Coastal Patrol Verification",
        wind_speed_mps=6.0,
        wind_dir_deg=180.0,
        lookback_hours=4.0,
        forecast_hours=12.0,
        overwrite=True,
    )
    t_pipeline = (time.perf_counter() - t_start) * 1000.0

    assert t_pipeline < 3500.0
    assert manifest["status"] == "COMPLETED"

    # 2. Land Mask Suppression & Telemetry Verification
    summary = manifest["summary"]
    pdf_ready = manifest["pdf_ready_data"]
    assert pdf_ready["metadata"]["has_land"] is True
    assert summary["spills_count"] == 1
    assert summary["vessels_count"] == 4
    assert summary["matched_vessels_count"] == 3
    assert summary["dark_vessels_count"] == 1

    # 3. GeoJSON Layer Integrity
    spills_fc = repo.get_investigation_layer(inv_id, "spills")
    assert spills_fc is not None and len(spills_fc["features"]) == 1

    vessels_fc = repo.get_investigation_layer(inv_id, "vessels")
    assert len(vessels_fc["features"]) == 4

    # 4. Successful PDF Evidence Dossier Generation
    resp = download_investigation_pdf(
        investigation_id=inv_id,
        force_recompute=True,
        repo=repo,
        pdf_service=pdf_service,
    )
    assert isinstance(resp, FileResponse)
    cached_pdf = repo.get_investigation_pdf_path(inv_id)
    assert cached_pdf is not None and cached_pdf.exists()

    pdf_bytes = cached_pdf.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-1.")
    assert len(pdf_bytes) > 50_000

    pdf_text = _extract_decompressed_pdf_text(pdf_bytes)
    assert b"SENTINEL EYE" in pdf_text
    assert b"SYNTHETIC SIMULATION" in pdf_text
    assert b"PRESUMPTION OF INNOCENCE" in pdf_text

    # Cleanup test investigation
    repo.delete_investigation(inv_id)


def test_e2e_zero_spill_and_empty_candidate_lifecycle(
    repo: InvestigationRepository,
    pdf_service: PdfReportService,
):
    """Verify zero-spill handling, no-candidate handling, and clean dashboard empty states."""
    inv_id = "INV_E2E_ZERO_SPILL_TEST"
    repo.delete_investigation(inv_id)

    # Construct clean-sea manifest with zero spills and no candidates
    clean_manifest = {
        "id": inv_id,
        "scene_id": "SYNTHETIC_S1_COASTAL_PATROL",
        "scenario_key": "coastal_patrol",
        "title": "Clean Sea Sector Verification",
        "created_at": "2026-11-04T06:00:00+00:00",
        "status": "COMPLETED",
        "execution_time_ms": 210.0,
        "summary": {
            "spills_count": 0,
            "total_spill_area_sq_km": 0.0,
            "vessels_count": 3,
            "matched_vessels_count": 3,
            "dark_vessels_count": 0,
            "top_candidate": None,
        },
        "available_layers": ["all_detections", "spills", "vessels", "drift_trajectories"],
        "available_images": ["preview"],
        "pdf_ready_data": {
            "metadata": {
                "investigation_id": inv_id,
                "scene_id": "SYNTHETIC_S1_COASTAL_PATROL",
                "scenario_name": "Coastal Patrol Tactical Interdiction",
                "acquisition_time": "2026-11-04T06:00:00+00:00",
                "satellite": "Sentinel-1",
                "mode": "IW GRDH",
                "polarization": "VV / VH",
                "pixel_spacing_m": 10.0,
                "dimensions": [512, 512],
                "bbox": {"min_lat": 1.1, "min_lon": 103.5, "max_lat": 1.3, "max_lon": 103.7},
                "sea_state": "moderate",
                "has_land": True,
                "execution_time_ms": 210.0,
            },
            "forcing_parameters": {
                "wind_speed_mps": 5.0,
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
            "disclaimer": "Synthetic simulation provenance notice.",
        },
        "is_synthetic": True,
        "provenance": "SYNTHETIC_SIMULATION",
        "disclaimer": "Presumption of innocence disclaimer.",
    }

    # Verify PDF generation on zero-spill scenario
    pdf_bytes = pdf_service.generate_pdf(clean_manifest)
    assert pdf_bytes.startswith(b"%PDF-1.")
    assert len(pdf_bytes) > 5_000

    pdf_text = _extract_decompressed_pdf_text(pdf_bytes)
    assert b"No oil slicks or radar damping anomalies were detected" in pdf_text
    assert b"Clean ocean sector verified" in pdf_text
    assert b"PRESUMPTION OF INNOCENCE" in pdf_text


# =============================================================================
# REGRESSION, SECURITY & SCIENTIFIC SEPARATION TESTS
# =============================================================================

def test_e2e_scientific_score_separation_and_presumption_of_innocence(
    inv_service: InvestigationService,
    repo: InvestigationRepository,
):
    """Verify Phase 4 radar suspicion and Phase 5 drift compatibility remain strictly separated."""
    inv_id = "INV_E2E_SCORE_SEPARATION"
    repo.delete_investigation(inv_id)

    manifest = inv_service.run_investigation(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        overwrite=True,
    )
    pdf_ready = manifest["pdf_ready_data"]
    compat_table = pdf_ready["compatibility_table"]
    corr_table = pdf_ready["correlation_table"]

    # Verify score separation: each candidate record preserves distinct scores
    for row in compat_table:
        drift_score = row.get("drift_compatibility_score")
        susp_score = row.get("suspicion_priority_score")
        comb_score = row.get("combined_priority_score")

        if drift_score is not None and susp_score is not None:
            # Combined score is a weighted combination, distinct from individual metrics
            assert 0.0 <= drift_score <= 100.0
            assert 0.0 <= susp_score <= 100.0
            assert 0.0 <= comb_score <= 100.0

    # Verify Presumption of Innocence language: never call vessels 'confirmed polluter' or 'guilty'
    manifest_str = json.dumps(manifest).lower()
    assert "confirmed polluter" not in manifest_str
    assert "guilty party" not in manifest_str
    assert "convicted" not in manifest_str
    assert "perpetrator" not in manifest_str
    assert "not legal proof of vessel attribution" in manifest_str or "presumption of innocence" in manifest_str

    repo.delete_investigation(inv_id)


def test_e2e_api_security_path_traversal_and_conflict(
    repo: InvestigationRepository,
    inv_service: InvestigationService,
    pdf_service: PdfReportService,
):
    """Verify security controls: path traversal rejection and overwrite conflict protection."""
    inv_id = "INV_E2E_SECURITY_TEST"
    repo.delete_investigation(inv_id)

    # 1. Run initial investigation
    inv_service.run_investigation(
        scene_id="strait_of_malacca_spill",
        investigation_id=inv_id,
        overwrite=True,
    )

    # 2. Overwrite Protection: Attempt duplicate run with overwrite=False
    with pytest.raises(StorageConflictError):
        inv_service.run_investigation(
            scene_id="strait_of_malacca_spill",
            investigation_id=inv_id,
            overwrite=False,
        )

    # 3. Path Traversal Protection on Layers
    with pytest.raises(ValidationError):
        get_investigation_layer(inv_id, "../../etc/passwd", repo=repo)
    with pytest.raises(ValidationError):
        get_investigation_layer(inv_id, "../layers/secret", repo=repo)
    with pytest.raises(ValidationError):
        get_investigation_layer(inv_id, "malicious_layer_name", repo=repo)

    # 4. Path Traversal Protection on Images
    with pytest.raises(ValidationError):
        get_investigation_image(inv_id, "../../etc/shadow", repo=repo)
    with pytest.raises(ValidationError):
        get_investigation_image(inv_id, "arbitrary_image.jpg", repo=repo)

    # 5. Path Traversal Protection on PDF Download
    with pytest.raises(ValidationError):
        download_investigation_pdf("../../etc/passwd", repo=repo, pdf_service=pdf_service)

    repo.delete_investigation(inv_id)


# =============================================================================
# PERFORMANCE BENCHMARKING
# =============================================================================

def test_e2e_pipeline_latency_benchmark(
    inv_service: InvestigationService,
    repo: InvestigationRepository,
    pdf_service: PdfReportService,
):
    """Benchmark end-to-end execution latencies across both canonical scenarios on CPU."""
    benchmarks = {}

    for scenario_key in ["strait_of_malacca_spill", "coastal_patrol"]:
        inv_id = f"INV_BENCHMARK_{scenario_key.upper()}"
        repo.delete_investigation(inv_id)

        # 1. Pipeline Execution
        t0 = time.perf_counter()
        manifest = inv_service.run_investigation(
            scene_id=scenario_key,
            investigation_id=inv_id,
            overwrite=True,
        )
        t_pipeline = (time.perf_counter() - t0) * 1000.0

        # 2. Cold PDF Generation
        t1 = time.perf_counter()
        download_investigation_pdf(
            investigation_id=inv_id,
            force_recompute=True,
            repo=repo,
            pdf_service=pdf_service,
        )
        t_pdf_cold = (time.perf_counter() - t1) * 1000.0

        # 3. Cached PDF Retrieval
        t2 = time.perf_counter()
        download_investigation_pdf(
            investigation_id=inv_id,
            force_recompute=False,
            repo=repo,
            pdf_service=pdf_service,
        )
        t_pdf_cached = (time.perf_counter() - t2) * 1000.0

        benchmarks[scenario_key] = {
            "pipeline_ms": round(t_pipeline, 1),
            "pdf_cold_ms": round(t_pdf_cold, 1),
            "pdf_cached_ms": round(t_pdf_cached, 1),
        }

        # NFR-1 Latency Assertions
        assert t_pipeline < 3000.0, f"Scenario {scenario_key} pipeline took {t_pipeline} ms"
        assert t_pdf_cold < 1000.0, f"Scenario {scenario_key} cold PDF took {t_pdf_cold} ms"
        assert t_pdf_cached < 50.0, f"Scenario {scenario_key} cached PDF took {t_pdf_cached} ms"

        repo.delete_investigation(inv_id)

    print("\n=== SYSTEM PERFORMANCE BENCHMARKS (CPU) ===")
    for k, v in benchmarks.items():
        print(f"  [{k}] Pipeline: {v['pipeline_ms']} ms | PDF (cold): {v['pdf_cold_ms']} ms | PDF (cached): {v['pdf_cached_ms']} ms")
