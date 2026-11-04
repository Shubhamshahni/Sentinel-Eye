"""Integration test suite for the ReportLab PDF Evidence Dossier Download Endpoint."""

from pathlib import Path
import pytest
from fastapi.responses import FileResponse

from backend.app.api.v1.investigations import download_investigation_pdf
from backend.app.core.errors import ResourceNotFoundError, ValidationError
from backend.app.services.pdf_report_service import PdfReportService
from backend.app.storage.repository import InvestigationRepository


@pytest.fixture
def repo() -> InvestigationRepository:
    """Fixture providing InvestigationRepository."""
    return InvestigationRepository()


@pytest.fixture
def pdf_service() -> PdfReportService:
    """Fixture providing PdfReportService."""
    return PdfReportService()


def test_pdf_endpoint_success_and_caching(
    repo: InvestigationRepository,
    pdf_service: PdfReportService,
):
    """Verify downloading PDF report returns valid FileResponse and caches to disk."""
    inv_id = "INV_20261104_045047_D88DE8"
    inv_dir = repo.get_investigation_dir(inv_id)
    cached_pdf = inv_dir / "report.pdf"

    # Clean any pre-existing cached report before test
    if cached_pdf.exists():
        cached_pdf.unlink()

    # 1. Initial request (generates and caches)
    resp = download_investigation_pdf(
        investigation_id=inv_id,
        force_recompute=True,
        repo=repo,
        pdf_service=pdf_service,
    )

    assert isinstance(resp, FileResponse)
    assert resp.media_type == "application/pdf"
    assert resp.filename == f"{inv_id}_evidence_dossier.pdf"
    assert "Content-Disposition" in resp.headers
    assert f"{inv_id}_evidence_dossier.pdf" in resp.headers["Content-Disposition"]

    # Verify cached file on disk
    assert cached_pdf.exists()
    pdf_bytes = cached_pdf.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-1.")
    assert len(pdf_bytes) > 50_000

    # 2. Subsequent request (serves from cache)
    cached_resp = download_investigation_pdf(
        investigation_id=inv_id,
        force_recompute=False,
        repo=repo,
        pdf_service=pdf_service,
    )
    assert isinstance(cached_resp, FileResponse)
    assert Path(cached_resp.path) == cached_pdf


def test_pdf_endpoint_not_found(
    repo: InvestigationRepository,
    pdf_service: PdfReportService,
):
    """Verify querying non-existent investigation ID raises ResourceNotFoundError (404)."""
    with pytest.raises(ResourceNotFoundError) as exc_info:
        download_investigation_pdf(
            investigation_id="INV_NONEXISTENT_999999",
            repo=repo,
            pdf_service=pdf_service,
        )
    assert "not found" in str(exc_info.value).lower()


@pytest.mark.parametrize("invalid_id", [
    "../../etc/passwd",
    "../INV_TRAVERSAL",
    "inv with spaces",
    "inv;rm -rf /",
    "inv$bad",
    "",
])
def test_pdf_endpoint_invalid_id_security(
    invalid_id: str,
    repo: InvestigationRepository,
    pdf_service: PdfReportService,
):
    """Verify path traversal and malicious characters raise ValidationError (400)."""
    with pytest.raises(ValidationError) as exc_info:
        download_investigation_pdf(
            investigation_id=invalid_id,
            repo=repo,
            pdf_service=pdf_service,
        )
    assert "invalid investigation_id" in str(exc_info.value).lower()
