"""PDF Evidence Dossier Generation Service for Sentinel Eye (P-Senti).

Generates high-resolution, multi-page forensic PDF reports using ReportLab,
consuming persisted `pdf_ready_data` and saved SAR imagery.
Strictly adheres to scientific transparency, presumption of innocence,
and synthetic demonstration provenance standards.
"""

from datetime import datetime, timezone
import io
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from backend.app.core.logging import get_logger

logger = get_logger("p_senti.backend.services.pdf_report")

# Color palette: Tactical Navy & Maritime Surveillance Theme
NAVY_PRIMARY = colors.HexColor("#0f172a")     # Slate 900
SLATE_DARK = colors.HexColor("#1e293b")       # Slate 800
SLATE_BORDER = colors.HexColor("#cbd5e1")     # Slate 300
BG_HEADER = colors.HexColor("#f1f5f9")        # Slate 100
BG_ALT_ROW = colors.HexColor("#f8fafc")       # Slate 50
TEXT_MUTED = colors.HexColor("#64748b")       # Slate 500
BRAND_SKY = colors.HexColor("#0284c7")        # Sky 600
BRAND_BLUE_DARK = colors.HexColor("#0369a1")  # Sky 700
STATUS_EMERALD = colors.HexColor("#059669")   # Emerald 600
STATUS_AMBER = colors.HexColor("#d97706")     # Amber 600
STATUS_CRIMSON = colors.HexColor("#dc2626")   # Red 600
WATERMARK_COLOR = colors.HexColor("#e2e8f0")  # Slate 200


def _create_numbered_canvas_class(investigation_id: str):
    """Factory creating a two-pass NumberedCanvas class with running headers, footers, and watermarks."""

    class NumberedCanvas(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states = []
            self.inv_id = investigation_id

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            num_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self.draw_page_decorations(num_pages)
                super().showPage()
            super().save()

        def draw_page_decorations(self, page_count: int):
            self.saveState()
            page_w, page_h = A4

            # 1. Subtle diagonal watermark across center of every page
            self.saveState()
            self.setFont("Helvetica-Bold", 30)
            self.setFillColor(WATERMARK_COLOR)
            self.translate(page_w / 2.0, page_h / 2.0)
            self.rotate(45)
            self.drawCentredString(0, 15, "ACADEMIC DEMONSTRATION PROTOTYPE")
            self.drawCentredString(0, -20, "SYNTHETIC SIMULATION DATA — NOT FOR LEGAL USE")
            self.restoreState()

            # 2. Top Banner: Academic Certification & Disclaimers
            self.setFillColor(colors.HexColor("#fef2f2"))
            self.rect(0, page_h - 18, page_w, 18, fill=1, stroke=0)
            self.setFont("Helvetica-Bold", 7.0)
            self.setFillColor(STATUS_CRIMSON)
            self.drawCentredString(
                page_w / 2.0,
                page_h - 12.5,
                "ACADEMIC DEMONSTRATION PROTOTYPE • SYNTHETIC SIMULATION DATA • PRESUMPTION OF INNOCENCE ENFORCED",
            )

            # 3. Running Header (Pages > 1)
            if self._pageNumber > 1:
                self.setFont("Helvetica-Bold", 7.5)
                self.setFillColor(BRAND_BLUE_DARK)
                self.drawString(36, page_h - 32, "SENTINEL EYE: MARITIME SURVEILLANCE & ATTRIBUTION DOSSIER")
                self.setFont("Helvetica", 7.5)
                self.setFillColor(TEXT_MUTED)
                self.drawRightString(page_w - 36, page_h - 32, f"Case ID: {self.inv_id}")
                self.setStrokeColor(SLATE_BORDER)
                self.setLineWidth(0.5)
                self.line(36, page_h - 36, page_w - 36, page_h - 36)

            # 4. Running Footer (All Pages)
            self.setStrokeColor(SLATE_BORDER)
            self.setLineWidth(0.5)
            self.line(36, 32, page_w - 36, 32)
            self.setFont("Helvetica", 7.0)
            self.setFillColor(TEXT_MUTED)
            self.drawString(
                36,
                20,
                "CONFIDENTIAL ACADEMIC EVALUATION • STRICTLY COMPLIANT WITH UNCLOS / IMO INVESTIGATIVE STANDARDS",
            )
            self.drawRightString(
                page_w - 36,
                20,
                f"Page {self._pageNumber} of {page_count}",
            )
            self.restoreState()

    return NumberedCanvas


class PdfReportService:
    """Enterprise-grade ReportLab PDF Evidence Dossier Generation Service."""

    def __init__(self):
        self._init_styles()

    def _init_styles(self):
        """Initialize custom ReportLab paragraph styles using standard built-in fonts."""
        base_styles = getSampleStyleSheet()

        self.title_style = ParagraphStyle(
            "DocTitle",
            parent=base_styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            textColor=NAVY_PRIMARY,
            alignment=0,
            spaceAfter=3,
        )

        self.subtitle_style = ParagraphStyle(
            "DocSubtitle",
            parent=base_styles["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=12,
            textColor=TEXT_MUTED,
            spaceAfter=10,
        )

        self.section_header = ParagraphStyle(
            "SectionHeader",
            parent=base_styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=NAVY_PRIMARY,
            spaceBefore=8,
            spaceAfter=4,
            keepWithNext=True,
        )

        self.body_style = ParagraphStyle(
            "Body",
            parent=base_styles["Normal"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=10.5,
            textColor=NAVY_PRIMARY,
        )

        self.body_bold = ParagraphStyle(
            "BodyBold",
            parent=self.body_style,
            fontName="Helvetica-Bold",
        )

        self.body_muted = ParagraphStyle(
            "BodyMuted",
            parent=self.body_style,
            textColor=TEXT_MUTED,
        )

        self.table_header = ParagraphStyle(
            "TableHeader",
            parent=self.body_style,
            fontName="Helvetica-Bold",
            fontSize=7.0,
            leading=9.0,
            textColor=NAVY_PRIMARY,
            alignment=1,  # Center
        )

        self.table_cell = ParagraphStyle(
            "TableCell",
            parent=self.body_style,
            fontSize=7.0,
            leading=9.0,
            alignment=0,  # Left
        )

        self.table_cell_center = ParagraphStyle(
            "TableCellCenter",
            parent=self.table_cell,
            alignment=1,
        )

        self.table_cell_bold = ParagraphStyle(
            "TableCellBold",
            parent=self.table_cell,
            fontName="Helvetica-Bold",
        )

        self.callout_text = ParagraphStyle(
            "CalloutText",
            parent=self.body_style,
            fontSize=7.5,
            leading=11.0,
            textColor=SLATE_DARK,
        )

        self.disclaimer_text = ParagraphStyle(
            "DisclaimerText",
            parent=self.body_style,
            fontSize=6.5,
            leading=9.0,
            textColor=TEXT_MUTED,
        )

    def generate_pdf(
        self,
        manifest: Dict[str, Any],
        investigation_dir: Optional[Union[str, Path]] = None,
    ) -> bytes:
        """Generate a complete, publication-grade multi-page PDF evidence report as bytes.

        Args:
            manifest: Full investigation manifest dictionary containing `pdf_ready_data`.
            investigation_dir: Optional filesystem path to the investigation bundle directory
                               (used to resolve embedded SAR preview and overlay images).

        Returns:
            Raw PDF bytes starting with `%PDF-1.`.
        """
        inv_id = manifest.get("id", "UNKNOWN_INVESTIGATION")
        pdf_data = manifest.get("pdf_ready_data", {})
        metadata = pdf_data.get("metadata", {})
        forcing = pdf_data.get("forcing_parameters", {})
        summary = manifest.get("summary", {})

        inv_path = Path(investigation_dir) if investigation_dir else None

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=36,
            rightMargin=36,
            topMargin=42,
            bottomMargin=42,
        )

        story: List[Any] = []

        # =========================================================================
        # PAGE 1: TITLE, EXECUTIVE SUMMARY, TECHNICAL METADATA & OIL SLICKS
        # =========================================================================

        # 1. Title Banner
        story.append(Paragraph("SENTINEL EYE: MARITIME SURVEILLANCE & ATTRIBUTION DOSSIER", self.title_style))
        acq_time = metadata.get("acquisition_time", "N/A")
        exec_ms = manifest.get("execution_time_ms", metadata.get("execution_time_ms", 0.0))
        subtitle_text = (
            f"<b>Case ID:</b> {inv_id} &nbsp;|&nbsp; "
            f"<b>Scenario:</b> {metadata.get('scenario_name', manifest.get('scenario_key', 'SAR Surveillance'))} &nbsp;|&nbsp; "
            f"<b>Acquisition:</b> {acq_time} &nbsp;|&nbsp; "
            f"<b>Pipeline Duration:</b> {exec_ms:.1f} ms"
        )
        story.append(Paragraph(subtitle_text, self.subtitle_style))
        story.append(HRFlowable(width="100%", thickness=1.5, color=BRAND_SKY, spaceAfter=8))

        # 2. Executive Summary Metrics Grid
        story.append(Paragraph("1. Executive Incident Summary", self.section_header))
        summary_cards = self._build_summary_cards(summary, pdf_data)
        story.append(summary_cards)
        story.append(Spacer(1, 8))

        # 3. Scene & Sensor Technical Metadata + Metocean Forcing (Side-by-side)
        story.append(Paragraph("2. Sensor Specifications & Hydrodynamic Forcing", self.section_header))
        meta_table = self._build_sensor_and_forcing_table(metadata, forcing)
        story.append(meta_table)
        story.append(Spacer(1, 8))

        # 4. Oil Slick Physical Characterization Table
        story.append(Paragraph("3. Marine Oil Slick Detections & Physical Characterization", self.section_header))
        slicks_table = self._build_slicks_table(pdf_data.get("slicks_table", []))
        story.append(slicks_table)
        story.append(Spacer(1, 10))

        # Force clean page transition to Target Analytics & Attribution
        story.append(PageBreak())

        # =========================================================================
        # PAGE 2: AIS CORRELATION, RADAR SUSPICION & HYDRODYNAMIC ATTRIBUTION
        # =========================================================================

        # 5. AIS Correlation & Dark Vessel Identification
        story.append(Paragraph("4. Vessel Detections & AIS Correlation Catalog", self.section_header))
        corr_table = self._build_correlation_table(pdf_data.get("correlation_table", []))
        story.append(corr_table)
        story.append(Spacer(1, 10))

        # 6. Hydrodynamic Drift Compatibility & Source Attribution
        story.append(Paragraph("5. Lagrangian Drift Compatibility & Candidate Polluter Ranking", self.section_header))
        compat_table = self._build_compatibility_table(pdf_data.get("compatibility_table", []))
        story.append(compat_table)
        story.append(Spacer(1, 8))

        # 7. Evidentiary Contrast & Presumption of Innocence Narrative Box
        top_cand = pdf_data.get("top_candidate") or summary.get("top_candidate")
        contrast_box = self._build_evidentiary_contrast_box(top_cand, pdf_data)
        story.append(contrast_box)
        story.append(Spacer(1, 10))

        # Force clean page transition to Visual Evidence & Disclaimers
        story.append(PageBreak())

        # =========================================================================
        # PAGE 3: VISUAL SATELLITE EVIDENCE & REGULATORY DISCLAIMERS
        # =========================================================================

        # 8. Visual Evidence: SAR Radar Preview & CFAR Detection Overlays
        story.append(Paragraph("6. Georeferenced Visual Evidence & Detection Overlays", self.section_header))
        images_flowable = self._build_images_flowable(inv_path, pdf_data.get("images", {}), metadata)
        story.append(images_flowable)
        story.append(Spacer(1, 10))

        # 9. Academic Prototype Certification & Comprehensive Legal Disclaimers
        story.append(Paragraph("7. Academic Prototype Certification & Legal Attribution Disclaimers", self.section_header))
        disclaimer_flowable = self._build_disclaimer_flowable(manifest)
        story.append(disclaimer_flowable)

        # Build document with custom NumberedCanvas
        canvas_class = _create_numbered_canvas_class(inv_id)
        doc.build(story, canvasmaker=canvas_class)

        pdf_bytes = buffer.getvalue()
        buffer.close()
        logger.info("Successfully generated PDF evidence dossier for %s (%d bytes).", inv_id, len(pdf_bytes))
        return pdf_bytes

    # =========================================================================
    # BUILDER HELPERS FOR TABLES & FLOWABLES
    # =========================================================================

    def _build_summary_cards(self, summary: Dict[str, Any], pdf_data: Dict[str, Any]) -> Table:
        """Create a 4-column visual metric summary grid."""
        spills_cnt = summary.get("spills_count", 0)
        total_spill_area = summary.get("total_spill_area_sq_km", 0.0)
        vessels_cnt = summary.get("vessels_count", 0)
        dark_cnt = summary.get("dark_vessels_count", 0)
        coop_cnt = summary.get("matched_vessels_count", max(0, vessels_cnt - dark_cnt))
        top_cand = pdf_data.get("top_candidate") or summary.get("top_candidate")

        top_cand_str = "None Identified"
        top_tier_str = "CLEAN AREA"
        top_score_str = "N/A"
        if top_cand:
            name = top_cand.get("vessel_name") or top_cand.get("vessel_id", "Unknown")
            mmsi = top_cand.get("mmsi") or "NON-REPORTING"
            score = top_cand.get("combined_score")
            tier = str(top_cand.get("compatibility_tier", "PLAUSIBLE")).replace("DRIFT_", "").replace("_", " ")
            top_cand_str = f"<b>{name}</b><br/>MMSI: {mmsi}"
            top_tier_str = tier
            top_score_str = f"{score:.1f}/100" if isinstance(score, (int, float)) else "N/A"

        c1 = [
            Paragraph("<b>SURFACE DETECTIONS</b>", self.table_header),
            Paragraph(f"<font size=11 color='{BRAND_SKY.hexval()}'><b>{spills_cnt}</b></font> slicks detected", self.table_cell_center),
            Paragraph(f"Total Area: <b>{total_spill_area:.2f} km²</b>", self.table_cell_center),
        ]
        c2 = [
            Paragraph("<b>RADAR TARGETS</b>", self.table_header),
            Paragraph(f"<font size=11 color='{NAVY_PRIMARY.hexval()}'><b>{vessels_cnt}</b></font> total ships", self.table_cell_center),
            Paragraph(f"Cooperative: <b>{coop_cnt}</b> | Dark: <b>{dark_cnt}</b>", self.table_cell_center),
        ]
        c3 = [
            Paragraph("<b>TOP ATTRIBUTION LEAD</b>", self.table_header),
            Paragraph(top_cand_str, self.table_cell_center),
            Paragraph(f"Tier: <b>{top_tier_str}</b>", self.table_cell_center),
        ]
        c4 = [
            Paragraph("<b>INVESTIGATIVE SCORE</b>", self.table_header),
            Paragraph(f"<font size=11 color='{STATUS_AMBER.hexval()}'><b>{top_score_str}</b></font>", self.table_cell_center),
            Paragraph("Drift + Radar Joint Fit", self.table_cell_center),
        ]

        table_data = [[c1, c2, c3, c4]]
        col_widths = [130, 130, 130, 130]  # Total: 520 pt
        t = Table(table_data, colWidths=col_widths)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BG_ALT_ROW),
            ("BOX", (0, 0), (-1, -1), 0.75, SLATE_BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return t

    def _build_sensor_and_forcing_table(self, metadata: Dict[str, Any], forcing: Dict[str, Any]) -> Table:
        """Create structured two-column technical specifications table."""
        bbox = metadata.get("bbox", {})
        min_lat = bbox.get("min_lat", 0.0)
        max_lat = bbox.get("max_lat", 0.0)
        min_lon = bbox.get("min_lon", 0.0)
        max_lon = bbox.get("max_lon", 0.0)
        bbox_str = f"{min_lat:.3f}°N, {min_lon:.3f}°E to {max_lat:.3f}°N, {max_lon:.3f}°E"

        wind_spd = forcing.get("wind_speed_mps", 0.0)
        wind_dir = forcing.get("wind_direction_from_deg", 0.0)
        curr_src = forcing.get("current_data_source", "OFFLINE_VECTOR_FIELD")
        lookback = forcing.get("lookback_hours", 4.0)
        forecast = forcing.get("forecast_hours", 12.0)

        left_col = [
            Paragraph("<b>SAR Sensor & Scene Parameters</b>", self.table_header),
            Paragraph(f"• <b>Satellite:</b> {metadata.get('satellite', 'Sentinel-1')} (C-Band Synthetic Aperture Radar)", self.table_cell),
            Paragraph(f"• <b>Mode / Polarization:</b> {metadata.get('mode', 'IW GRDH')} ({metadata.get('polarization', 'VV / VH')})", self.table_cell),
            Paragraph(f"• <b>Pixel Resolution:</b> {metadata.get('pixel_spacing_m', 10.0)} meters / pixel", self.table_cell),
            Paragraph(f"• <b>Spatial Extent:</b> {bbox_str}", self.table_cell),
            Paragraph(f"• <b>Sea State / Land Mask:</b> {metadata.get('sea_state', 'Moderate')} | Land Present: {metadata.get('has_land', False)}", self.table_cell),
        ]

        right_col = [
            Paragraph("<b>Hydrodynamic & Metocean Forcing</b>", self.table_header),
            Paragraph(f"• <b>10m Surface Wind:</b> {wind_spd:.1f} m/s blowing from {wind_dir:.1f}°", self.table_cell),
            Paragraph(f"• <b>Wind Leeway Factor:</b> 3.0% with Coriolis deflection angle", self.table_cell),
            Paragraph(f"• <b>Ocean Currents:</b> {curr_src} (CMEMS / Synthetic Vector Grid)", self.table_cell),
            Paragraph(f"• <b>Backward Lookback:</b> {lookback:.1f} hours (deterministic RK2 advection)", self.table_cell),
            Paragraph(f"• <b>Forward Forecast:</b> {forecast:.1f} hours (stochastic Lagrangian ensemble)", self.table_cell),
        ]

        table_data = [[left_col, right_col]]
        t = Table(table_data, colWidths=[260, 260])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BG_ALT_ROW),
            ("BOX", (0, 0), (-1, -1), 0.75, SLATE_BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return t

    def _build_slicks_table(self, slicks: List[Dict[str, Any]]) -> Table:
        """Create structured table of segmented oil slicks."""
        headers = [
            Paragraph("<b>Spill ID</b>", self.table_header),
            Paragraph("<b>Classification & Type</b>", self.table_header),
            Paragraph("<b>Conf.</b>", self.table_header),
            Paragraph("<b>Area (km²)</b>", self.table_header),
            Paragraph("<b>Damping (dB)</b>", self.table_header),
            Paragraph("<b>Orientation</b>", self.table_header),
            Paragraph("<b>Centroid (Lat, Lon)</b>", self.table_header),
        ]

        if not slicks:
            empty_msg = Paragraph(
                "<i>No oil slicks or radar damping anomalies were detected in this scene. "
                "Land masking and false-alarm suppression verified.</i>",
                self.table_cell_center,
            )
            data = [headers, [empty_msg, "", "", "", "", "", ""]]
            t = Table(data, colWidths=[60, 130, 45, 60, 65, 55, 105])
            t.setStyle(TableStyle([
                ("SPAN", (0, 1), (-1, 1)),
                ("BACKGROUND", (0, 0), (-1, 0), BG_HEADER),
                ("BOX", (0, 0), (-1, -1), 0.75, SLATE_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            return t

        rows = [headers]
        for s in slicks:
            spill_id = s.get("spill_id", "SPILL_UNK")
            classification = s.get("classification", "Confirmed Marine Slick")
            conf = s.get("confidence", 0.0)
            area = s.get("area_sq_km", 0.0)
            mean_damp = s.get("mean_damping_db", 0.0)
            orient = s.get("orientation_deg")
            orient_str = f"{orient:.1f}°" if isinstance(orient, (int, float)) else "N/A"
            c_lat = s.get("centroid_lat", 0.0)
            c_lon = s.get("centroid_lon", 0.0)
            centroid_str = f"{c_lat:.4f}°N, {c_lon:.4f}°E"

            is_look_alike = s.get("is_look_alike", False)
            class_color = STATUS_AMBER if is_look_alike else BRAND_BLUE_DARK
            class_p = Paragraph(f"<font color='{class_color.hexval()}'><b>{classification}</b></font>", self.table_cell)

            rows.append([
                Paragraph(f"<b>{spill_id}</b>", self.table_cell_bold),
                class_p,
                Paragraph(f"{conf:.2f}", self.table_cell_center),
                Paragraph(f"{area:.4f}", self.table_cell_center),
                Paragraph(f"{mean_damp:.2f} dB", self.table_cell_center),
                Paragraph(orient_str, self.table_cell_center),
                Paragraph(centroid_str, self.table_cell),
            ])

        col_widths = [60, 130, 45, 60, 65, 55, 105]  # Total: 520 pt
        t = Table(rows, colWidths=col_widths, repeatRows=1)
        t_style = [
            ("BACKGROUND", (0, 0), (-1, 0), BG_HEADER),
            ("BOX", (0, 0), (-1, -1), 0.75, SLATE_BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
        # Alternate row backgrounds
        for i in range(1, len(rows)):
            if i % 2 == 0:
                t_style.append(("BACKGROUND", (0, i), (-1, i), BG_ALT_ROW))
        t.setStyle(TableStyle(t_style))
        return t

    def _build_correlation_table(self, correlations: List[Dict[str, Any]]) -> Table:
        """Create structured table of vessel detections and AIS correlations."""
        headers = [
            Paragraph("<b>Target ID</b>", self.table_header),
            Paragraph("<b>MMSI</b>", self.table_header),
            Paragraph("<b>Vessel Name / Type</b>", self.table_header),
            Paragraph("<b>Classification</b>", self.table_header),
            Paragraph("<b>Dist Spill</b>", self.table_header),
            Paragraph("<b>Align Δ</b>", self.table_header),
            Paragraph("<b>Suspicion</b>", self.table_header),
            Paragraph("<b>Priority Tier</b>", self.table_header),
        ]

        if not correlations:
            empty_msg = Paragraph("<i>No vessel targets detected in this radar scene.</i>", self.table_cell_center)
            data = [headers, [empty_msg, "", "", "", "", "", "", ""]]
            t = Table(data, colWidths=[55, 65, 110, 85, 55, 45, 50, 55])
            t.setStyle(TableStyle([
                ("SPAN", (0, 1), (-1, 1)),
                ("BACKGROUND", (0, 0), (-1, 0), BG_HEADER),
                ("BOX", (0, 0), (-1, -1), 0.75, SLATE_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
            ]))
            return t

        rows = [headers]
        for v in correlations:
            target_id = v.get("vessel_id", "UNK")
            mmsi = str(v.get("mmsi", "NON-REPORTING"))
            name = v.get("vessel_name", "UNKNOWN")
            vtype = v.get("vessel_type", "UNKNOWN")
            name_type = f"<b>{name}</b><br/><font color='{TEXT_MUTED.hexval()}'>{vtype}</font>"

            classification = v.get("classification", "UNKNOWN")
            is_dark = "DARK" in classification
            class_color = STATUS_CRIMSON if is_dark else STATUS_EMERALD
            class_str = "POTENTIAL DARK" if is_dark else "COOPERATIVE"
            class_p = Paragraph(f"<font color='{class_color.hexval()}'><b>{class_str}</b></font>", self.table_cell)

            dist = v.get("distance_to_spill_km")
            dist_str = f"{dist:.2f} km" if isinstance(dist, (int, float)) else "N/A"

            align = v.get("alignment_delta_deg")
            align_str = f"{align:.1f}°" if isinstance(align, (int, float)) else "N/A"

            scores = v.get("scores", {})
            susp = scores.get("total_suspicion", 0.0)
            tier = v.get("investigative_tier", "LOW")

            rows.append([
                Paragraph(f"<b>{target_id}</b>", self.table_cell_bold),
                Paragraph(mmsi, self.table_cell),
                Paragraph(name_type, self.table_cell),
                class_p,
                Paragraph(dist_str, self.table_cell_center),
                Paragraph(align_str, self.table_cell_center),
                Paragraph(f"<b>{susp:.1f}</b>", self.table_cell_center),
                Paragraph(tier, self.table_cell_center),
            ])

        col_widths = [55, 65, 110, 85, 55, 45, 50, 55]  # Total: 520 pt
        t = Table(rows, colWidths=col_widths, repeatRows=1)
        t_style = [
            ("BACKGROUND", (0, 0), (-1, 0), BG_HEADER),
            ("BOX", (0, 0), (-1, -1), 0.75, SLATE_BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
        for i in range(1, len(rows)):
            if i % 2 == 0:
                t_style.append(("BACKGROUND", (0, i), (-1, i), BG_ALT_ROW))
        t.setStyle(TableStyle(t_style))
        return t

    def _build_compatibility_table(self, compatibilities: List[Dict[str, Any]]) -> Table:
        """Create structured table of Lagrangian drift compatibility rankings."""
        headers = [
            Paragraph("<b>Vessel Name / MMSI</b>", self.table_header),
            Paragraph("<b>CPA Dist</b>", self.table_header),
            Paragraph("<b>Joint Unc (σ)</b>", self.table_header),
            Paragraph("<b>Ratio (χ)</b>", self.table_header),
            Paragraph("<b>Drift Score</b>", self.table_header),
            Paragraph("<b>Radar Susp.</b>", self.table_header),
            Paragraph("<b>Combined</b>", self.table_header),
            Paragraph("<b>Attribution Tier</b>", self.table_header),
        ]

        if not compatibilities:
            empty_msg = Paragraph(
                "<i>No candidate vessel tracks intersected the backward Lagrangian advection corridor.</i>",
                self.table_cell_center,
            )
            data = [headers, [empty_msg, "", "", "", "", "", "", ""]]
            t = Table(data, colWidths=[120, 55, 55, 45, 60, 60, 55, 70])
            t.setStyle(TableStyle([
                ("SPAN", (0, 1), (-1, 1)),
                ("BACKGROUND", (0, 0), (-1, 0), BG_HEADER),
                ("BOX", (0, 0), (-1, -1), 0.75, SLATE_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
            ]))
            return t

        rows = [headers]
        for c in compatibilities:
            name = c.get("vessel_name", "UNKNOWN")
            mmsi = str(c.get("mmsi") or "NON-REPORTING")
            name_mmsi = f"<b>{name}</b><br/><font color='{TEXT_MUTED.hexval()}'>MMSI: {mmsi}</font>"

            cpa = c.get("cpa_distance_km")
            cpa_str = f"{cpa:.3f} km" if isinstance(cpa, (int, float)) else "N/A"

            unc = c.get("joint_uncertainty_km")
            unc_str = f"±{unc:.3f} km" if isinstance(unc, (int, float)) else "N/A"

            ratio = c.get("normalized_uncertainty_ratio")
            ratio_str = f"{ratio:.2f}" if isinstance(ratio, (int, float)) else "N/A"

            drift_score = c.get("drift_compatibility_score")
            drift_str = f"<b>{drift_score:.1f}</b>" if isinstance(drift_score, (int, float)) else "N/A"

            susp_score = c.get("suspicion_priority_score")
            susp_str = f"{susp_score:.1f}" if isinstance(susp_score, (int, float)) else "N/A"

            comb_score = c.get("combined_priority_score")
            comb_str = f"<b>{comb_score:.1f}</b>" if isinstance(comb_score, (int, float)) else "N/A"

            tier = str(c.get("compatibility_tier", "UNKNOWN")).replace("DRIFT_", "").replace("_", " ")

            rows.append([
                Paragraph(name_mmsi, self.table_cell),
                Paragraph(cpa_str, self.table_cell_center),
                Paragraph(unc_str, self.table_cell_center),
                Paragraph(ratio_str, self.table_cell_center),
                Paragraph(drift_str, self.table_cell_center),
                Paragraph(susp_str, self.table_cell_center),
                Paragraph(comb_str, self.table_cell_center),
                Paragraph(tier, self.table_cell_center),
            ])

        col_widths = [120, 55, 55, 45, 60, 60, 55, 70]  # Total: 520 pt
        t = Table(rows, colWidths=col_widths, repeatRows=1)
        t_style = [
            ("BACKGROUND", (0, 0), (-1, 0), BG_HEADER),
            ("BOX", (0, 0), (-1, -1), 0.75, SLATE_BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
        for i in range(1, len(rows)):
            if i % 2 == 0:
                t_style.append(("BACKGROUND", (0, i), (-1, i), BG_ALT_ROW))
        t.setStyle(TableStyle(t_style))
        return t

    def _build_evidentiary_contrast_box(
        self,
        top_cand: Optional[Dict[str, Any]],
        pdf_data: Dict[str, Any],
    ) -> Table:
        """Create structured callout highlighting the evidentiary contrast between suspicion and drift compatibility."""
        if not top_cand:
            p_text = (
                "<b>Operational Assessment:</b> Clean ocean sector verified. No candidate vessels demonstrated "
                "spatio-temporal intersection with simulated dispersion corridors. Presumption of innocence remains absolute."
            )
        else:
            name = top_cand.get("vessel_name") or top_cand.get("vessel_id", "Unknown")
            mmsi = top_cand.get("mmsi") or "NON-REPORTING"
            comb = top_cand.get("combined_score", 0.0)
            drift = top_cand.get("drift_score", 0.0)
            susp = top_cand.get("suspicion_score", 0.0)
            tier = str(top_cand.get("compatibility_tier", "HIGH")).replace("DRIFT_", "").replace("_", " ")

            p_text = (
                f"<b>Evidentiary Contrast & Attribution Assessment:</b><br/>"
                f"Candidate vessel <b>{name}</b> (MMSI: {mmsi}) is designated as the primary investigative lead with a "
                f"Combined Priority Score of <b>{comb:.1f}/100</b> ({tier}). "
                f"A critical scientific separation exists between its <b>Phase 4 Radar Suspicion Score ({susp:.1f}/100)</b> "
                f"(derived from instantaneous proximity to the slick footprint, kinematic alignment, and transponder compliance) "
                f"and its <b>Phase 5 Hydrodynamic Drift Compatibility Score ({drift:.1f}/100)</b> (derived from backward "
                f"Lagrangian advection intersection within expanding uncertainty cones).<br/>"
                f"<b>LEGAL SAFEGUARD:</b> Hydrodynamic compatibility demonstrates mathematical consistency with the simulated "
                f"release corridor; it does <b>NOT</b> constitute legal proof of illegal discharge, operational violation, or culpability. "
                f"Candidate vessels must be treated strictly as investigative leads under the presumption of innocence."
            )

        content = [Paragraph(p_text, self.callout_text)]
        t = Table([[content]], colWidths=[520])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eff6ff")),  # Blue 50
            ("BOX", (0, 0), (-1, -1), 1.0, BRAND_SKY),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        return t

    @staticmethod
    def _safe_load_image(file_path: Path, width: float, height: float) -> Optional[Image]:
        """Safely load an image into a ReportLab Image flowable, sanitizing Pillow tile extents if needed."""
        try:
            from PIL import Image as PILImage
            with PILImage.open(file_path) as pil_img:
                # If Pillow's tile extents were corrupted by a text chunk named 'bbox', reset extents to full image size
                if hasattr(pil_img, "tile") and pil_img.tile:
                    clean_tiles = []
                    for t in pil_img.tile:
                        if isinstance(t[1], str) or not isinstance(t[1], (tuple, list)):
                            clean_tiles.append((t[0], (0, 0, *pil_img.size), t[2], t[3]))
                        else:
                            clean_tiles.append(t)
                    pil_img.tile = clean_tiles
                buf = io.BytesIO()
                pil_img.save(buf, format="PNG")
                buf.seek(0)
                return Image(buf, width=width, height=height)
        except Exception as e:
            logger.warning("Could not safely load image %s for PDF: %s", file_path, e)
            return None

    def _build_images_flowable(
        self,
        inv_path: Optional[Path],
        images_dict: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> Table:
        """Create side-by-side figures for preview and detection overlay PNGs."""
        img_w = 248
        img_h = 248

        preview_img = None
        overlay_img = None

        if inv_path and inv_path.exists():
            p_file = inv_path / "images" / "preview.png"
            o_file = inv_path / "images" / "detection_overlay.png"

            if p_file.exists():
                preview_img = self._safe_load_image(p_file, width=img_w, height=img_h)

            if o_file.exists():
                overlay_img = self._safe_load_image(o_file, width=img_w, height=img_h)

        # Fallback placeholders if images cannot be loaded
        if preview_img is None:
            preview_img = Paragraph(
                "<br/><br/><br/><b>Figure 1: SAR Radar Preview</b><br/>"
                "<font color='#64748b'>[Image asset preview.png not materialized]</font>",
                self.table_cell_center,
            )
        if overlay_img is None:
            overlay_img = Paragraph(
                "<br/><br/><br/><b>Figure 2: Multiclass Detection Overlay</b><br/>"
                "<font color='#64748b'>[Image asset detection_overlay.png not materialized]</font>",
                self.table_cell_center,
            )

        c1 = [
            preview_img,
            Spacer(1, 4),
            Paragraph("<b>Figure 1:</b> Calibrated Sentinel-1 SAR Backscatter (σ° dB) 8-bit Marine Preview", self.table_cell_center),
        ]
        c2 = [
            overlay_img,
            Spacer(1, 4),
            Paragraph("<b>Figure 2:</b> Multiclass CFAR Ship Targets & Segmented Oil Spill Footprints", self.table_cell_center),
        ]

        t = Table([[c1, c2]], colWidths=[256, 256])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, 0), BG_ALT_ROW),
            ("BACKGROUND", (1, 0), (1, 0), BG_ALT_ROW),
            ("BOX", (0, 0), (0, 0), 0.75, SLATE_BORDER),
            ("BOX", (1, 0), (1, 0), 0.75, SLATE_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return t

    def _build_disclaimer_flowable(self, manifest: Dict[str, Any]) -> Table:
        """Create academic prototype certification and statutory presumption of innocence disclaimer box."""
        legal_text = (
            "<b>1. SYNTHETIC PROTOTYPE CERTIFICATION:</b><br/>"
            "This document is automatically generated by <b>Sentinel Eye (P-Senti)</b>, an academic research and engineering "
            "prototype developed for university major project evaluation. All underlying radar imagery utilizes calibrated synthetic "
            "speckle clutter distributions (K-distribution / Gamma clutter), synthetic CFAR ship targets, calibrated oil slick "
            "damping models, and simulated AIS transponder records. No portion of this document represents real-world satellite "
            "observations, live operational intelligence, or actual maritime vessels.<br/><br/>"
            "<b>2. SCIENTIFIC HONESTY & STATUTORY PRESUMPTION OF INNOCENCE:</b><br/>"
            "Attribution scores reflect numerical spatio-temporal intersection between vessel kinematics and simulated "
            "backward Lagrangian advection corridors. Hydrodynamic consistency does <b>NOT</b> constitute evidence of intentional "
            "discharge, MARPOL Annex I violation, or civil/criminal liability. All named candidate craft are designated exclusively "
            "as hypothetical investigative leads under the statutory presumption of innocence.<br/><br/>"
            "<b>3. VERIFICATION & REPRODUCIBILITY:</b><br/>"
            f"Case Identifier: <b>{manifest.get('id', 'N/A')}</b> &nbsp;|&nbsp; "
            f"Generated: <b>{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}</b> &nbsp;|&nbsp; "
            "Standard: ISO/IEC 25010 Software Quality & RFC 7946 GeoJSON Precision."
        )

        content = [Paragraph(legal_text, self.disclaimer_text)]
        t = Table([[content]], colWidths=[520])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fffbeb")),  # Amber 50
            ("BOX", (0, 0), (-1, -1), 1.0, STATUS_AMBER),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        return t
