"""Professional ReportLab PDF assessment report generator."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from risk_engine.risk_calculations import calculate_hazard_index
from src.models import (
    RISK_LEVEL_HIGH,
    RISK_LEVEL_INSUFFICIENT,
    RISK_LEVEL_INVESTIGATION,
    RISK_LEVEL_LOW,
    RISK_LEVEL_MODERATE,
    AssessmentResult,
    map_medium_category,
)
from src.reference_data import ReferenceDataManager

NAVY = colors.HexColor("#0F2942")
TEAL = colors.HexColor("#0D9488")
SLATE_BG = colors.HexColor("#F8FAFC")
BORDER_GRAY = colors.HexColor("#CBD5E1")
TEXT_DARK = colors.HexColor("#0F172A")
TEXT_MUTED = colors.HexColor("#475569")

DISCLAIMER_TEXT = (
    "This report provides preliminary environmental exposure and risk-screening information "
    "based on the data and assumptions entered by the user. It is not a substitute for "
    "accredited laboratory testing, professional environmental risk assessment, medical advice, "
    "or regulatory evaluation."
)

RISK_PDF_COLORS: dict[str, tuple[colors.Color, colors.Color]] = {
    RISK_LEVEL_LOW: (colors.HexColor("#DCFCE7"), colors.HexColor("#14532D")),
    RISK_LEVEL_MODERATE: (colors.HexColor("#FEF9C3"), colors.HexColor("#713F12")),
    RISK_LEVEL_HIGH: (colors.HexColor("#FEE2E2"), colors.HexColor("#7F1D1D")),
    RISK_LEVEL_INSUFFICIENT: (colors.HexColor("#F1F5F9"), colors.HexColor("#334155")),
    RISK_LEVEL_INVESTIGATION: (colors.HexColor("#E0F2FE"), colors.HexColor("#0C4A6E")),
}


class _NumberedReportCanvas(canvas.Canvas):
    """Canvas subclass rendering clean running headers (pages 2+) and 'Page X of Y' footers."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages: int) -> None:
        page_num = self._pageNumber
        width, height = A4

        if page_num > 1:
            self.saveState()
            self.setFillColor(NAVY)
            self.rect(0, height - 14 * mm, width, 14 * mm, stroke=0, fill=1)
            self.setFillColor(TEAL)
            self.rect(0, height - 15 * mm, width, 1 * mm, stroke=0, fill=1)
            self.setFillColor(colors.white)
            self.setFont("Helvetica-Bold", 9)
            self.drawString(16 * mm, height - 9.5 * mm, "Environmental Contamination Exposure & Risk Assessment Report")
            self.restoreState()

        # Footer on every page
        self.saveState()
        self.setStrokeColor(BORDER_GRAY)
        self.setLineWidth(0.6)
        self.line(16 * mm, 14 * mm, width - 16 * mm, 14 * mm)
        self.setFillColor(TEXT_MUTED)
        self.setFont("Helvetica", 7.8)
        self.drawString(
            16 * mm,
            9.5 * mm,
            "Preliminary Screening Report — Not a medical diagnosis or regulatory evaluation.",
        )
        self.drawRightString(width - 16 * mm, 9.5 * mm, f"Page {page_num} of {total_pages}")
        self.restoreState()


def _esc(text: object) -> str:
    """Normalize non-WinAnsi symbols for built-in Helvetica and escape XML markup."""
    s = str(text if text is not None else "")
    for src, dst in {
        "≥": ">=",
        "≤": "<=",
        "→": "->",
        "•": "-",
        "μ": "µ",
        "–": "-",
        "—": "-",
        "×": "x",
    }.items():
        s = s.replace(src, dst)
    s = s.encode("cp1252", "replace").decode("cp1252")
    return html.escape(s)


def _p(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(_esc(text), style)


def _styled_kv_table(rows: list[tuple[str, str]], styles: dict[str, ParagraphStyle], col_widths: list[float]) -> Table:
    data = [[_p(k, styles["tbl_key"]), _p(v, styles["tbl_val"])] for k, v in rows]
    tbl = Table(data, colWidths=col_widths, repeatRows=0)
    tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 0), (-1, -1), [SLATE_BG, colors.white]),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER_GRAY),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER_GRAY),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return tbl


def _styled_grid_table(
    headers: list[str],
    rows: list[list[str]],
    styles: dict[str, ParagraphStyle],
    col_widths: list[float],
) -> Table:
    data = [[_p(h, styles["tbl_hdr"]) for h in headers]]
    for row in rows:
        data.append([_p(cell, styles["tbl_val"]) for cell in row])
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SLATE_BG]),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER_GRAY),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER_GRAY),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def _collect_scientific_references(
    result: AssessmentResult,
    ref_mgr: Optional[ReferenceDataManager] = None,
) -> list[list[str]]:
    """Gather traceable reference rows using live DB metadata with stored-snapshot fallbacks."""
    mgr = ref_mgr or ReferenceDataManager()
    inp = result.inputs
    ind = result.indicators
    entry = mgr.lookup_raw(inp.contaminant_name)
    refs_rows: list[list[str]] = []
    seen_labels: set[str] = set()

    if entry:
        med_cat = map_medium_category(inp.affected_medium)
        bm = mgr.get_medium_benchmark(entry, med_cat)
        if bm and ind.reference_guideline_value is not None:
            refs_rows.append(
                [
                    bm.organization,
                    bm.source_document,
                    f"{ind.reference_guideline_value:g} {ind.reference_guideline_unit or bm.unit} (Medium Benchmark)",
                    bm.notes or bm.source_document,
                    bm.publication_year,
                ]
            )
            seen_labels.add("benchmark")
        tox_refs = mgr.get_route_toxicity_references(entry, inp.exposure_pathway, med_cat)
        for key, label, stored_val, stored_unit in [
            ("noncancer_ref", "Non-Cancer Reference", ind.reference_dose_rfd, ind.reference_dose_unit),
            ("cancer_ref", "Carcinogenic Reference", ind.cancer_slope_factor, ind.cancer_slope_unit),
        ]:
            tref = tox_refs.get(key)
            if tref is not None and stored_val is not None:
                refs_rows.append(
                    [
                        tref.organization,
                        tref.source_document,
                        f"{stored_val:g} {stored_unit or tref.unit} ({tref.parameter_type})",
                        f"{label} — Endpoint: {ind.target_endpoint or tref.target_endpoint}",
                        tref.publication_year,
                    ]
                )
                seen_labels.add(key)
        if inp.exposure_pathway == "Dermal contact":
            if tox_refs.get("dermal_abs_soil") is not None:
                refs_rows.append(
                    [
                        "US EPA",
                        str(tox_refs.get("dermal_abs_source", "US EPA RAGS Part E")),
                        f"{tox_refs['dermal_abs_soil']} (ABSd, unitless)",
                        "Dermal absorption fraction from soil",
                        "2004",
                    ]
                )
            if tox_refs.get("dermal_kp_water_cm_hr") is not None:
                refs_rows.append(
                    [
                        "US EPA",
                        str(tox_refs.get("dermal_kp_source", "US EPA RAGS Part E")),
                        f"{tox_refs['dermal_kp_water_cm_hr']} cm/hr (Kp)",
                        "Dermal permeability coefficient in water",
                        "2004",
                    ]
                )

    # Preserve stored historical reference citations even if the DB was later edited/deleted
    if "benchmark" not in seen_labels and ind.reference_guideline_value is not None and ind.reference_guideline_source:
        refs_rows.append(
            [
                "Stored Assessment Citation",
                ind.reference_guideline_source,
                f"{ind.reference_guideline_value:g} {ind.reference_guideline_unit or ''} (Medium Benchmark)",
                f"Historical snapshot ({ind.reference_db_version})",
                "Recorded",
            ]
        )
    if "noncancer_ref" not in seen_labels and ind.reference_dose_rfd is not None and ind.reference_dose_source:
        refs_rows.append(
            [
                "Stored Assessment Citation",
                ind.reference_dose_source,
                f"{ind.reference_dose_rfd:g} {ind.reference_dose_unit or ''} (RfD / RfC)",
                f"Endpoint: {ind.target_endpoint or 'Systemic'} ({ind.reference_db_version})",
                "Recorded",
            ]
        )
    if "cancer_ref" not in seen_labels and ind.cancer_slope_factor is not None and ind.cancer_slope_source:
        refs_rows.append(
            [
                "Stored Assessment Citation",
                ind.cancer_slope_source,
                f"{ind.cancer_slope_factor:g} {ind.cancer_slope_unit or ''} (CSF / IUR)",
                f"Endpoint: {ind.target_endpoint or 'Carcinogenic'} ({ind.reference_db_version})",
                "Recorded",
            ]
        )
    return refs_rows


def build_reportlab_pdf_bytes(
    result: AssessmentResult,
    all_history_results: Optional[list[AssessmentResult]] = None,
    ref_mgr: Optional[ReferenceDataManager] = None,
) -> bytes:
    """Build a structured, multi-section ReportLab PDF for an AssessmentResult."""
    if result is None:
        raise ValueError("Cannot generate PDF report: assessment record is missing.")

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title=f"Environmental Risk Assessment Report - {result.assessment_id}",
        author="Environmental Contamination Exposure & Risk Assessment Calculator",
    )

    base = getSampleStyleSheet()
    styles: dict[str, ParagraphStyle] = {
        "cover_app": ParagraphStyle("cover_app", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11, textColor=TEAL, spaceAfter=6),
        "cover_title": ParagraphStyle("cover_title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=21, leading=26, textColor=NAVY, alignment=TA_LEFT, spaceAfter=8),
        "cover_sub": ParagraphStyle("cover_sub", parent=base["Normal"], fontName="Helvetica", fontSize=10.5, leading=14, textColor=TEXT_MUTED, spaceAfter=14),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=NAVY, spaceBefore=10, spaceAfter=4),
        "body": ParagraphStyle("body", parent=base["Normal"], fontName="Helvetica", fontSize=9.3, leading=13.5, textColor=TEXT_DARK, spaceAfter=5),
        "muted": ParagraphStyle("muted", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=8.5, leading=12, textColor=TEXT_MUTED, spaceAfter=4),
        "tbl_hdr": ParagraphStyle("tbl_hdr", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.4, leading=11, textColor=colors.white),
        "tbl_key": ParagraphStyle("tbl_key", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.5, leading=11.5, textColor=NAVY),
        "tbl_val": ParagraphStyle("tbl_val", parent=base["Normal"], fontName="Helvetica", fontSize=8.4, leading=11.5, textColor=TEXT_DARK),
        "banner": ParagraphStyle("banner", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11, leading=14, alignment=TA_LEFT),
        "disclaimer": ParagraphStyle("disclaimer", parent=base["Normal"], fontName="Helvetica", fontSize=8.6, leading=12.5, textColor=TEXT_DARK),
    }

    inp = result.inputs
    ind = result.indicators
    avail_w = A4[0] - 32 * mm  # ~178 mm
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    assess_dt = result.timestamp.replace("T", " ").replace("+00:00", " UTC")

    story: list[Any] = []

    # ------------------------------------------------------------------
    # A. REPORT COVER
    # ------------------------------------------------------------------
    cover_bar = Table([[""]], colWidths=[avail_w], rowHeights=[4 * mm])
    cover_bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY)]))
    story.append(cover_bar)
    teal_bar = Table([[""]], colWidths=[avail_w], rowHeights=[1.5 * mm])
    teal_bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TEAL)]))
    story.append(teal_bar)
    story.append(Spacer(1, 14 * mm))

    story.append(_p("Environmental Contamination Exposure & Risk Assessment Calculator", styles["cover_app"]))
    story.append(_p("Environmental Contamination Exposure & Risk Assessment", styles["cover_title"]))
    story.append(
        _p(
            "Structured Preliminary Screening & Exposure Evaluation Report generated from documented case parameters.",
            styles["cover_sub"],
        )
    )
    story.append(HRFlowable(width="100%", thickness=1, color=BORDER_GRAY))
    story.append(Spacer(1, 8 * mm))

    story.append(
        _styled_kv_table(
            [
                ("Assessment ID", result.assessment_id),
                ("Assessment Date & Time", assess_dt),
                ("Report Generation Date", generated_at),
                ("Contaminant Evaluated", inp.contaminant_name),
                ("Affected Environmental Medium", inp.affected_medium),
                ("Exposure Pathway", inp.exposure_pathway),
                ("Screening Status", result.risk_label),
                ("Reference Database Version", ind.reference_db_version),
            ],
            styles,
            [58 * mm, avail_w - 58 * mm],
        )
    )
    story.append(Spacer(1, 8 * mm))

    if inp.is_sample_demo:
        demo_tbl = Table(
            [[_p("ILLUSTRATIVE DEMONSTRATION CASE: This record is an academic demonstration example and not a verified real-world contamination incident.", styles["tbl_val"])]],
            colWidths=[avail_w],
        )
        demo_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#E0F2FE")),
                    ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#0284C7")),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(demo_tbl)
        story.append(Spacer(1, 6 * mm))

    disc_cover = Table([[_p(DISCLAIMER_TEXT, styles["disclaimer"])]], colWidths=[avail_w])
    disc_cover.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SLATE_BG),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER_GRAY),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(disc_cover)
    story.append(PageBreak())

    # ------------------------------------------------------------------
    # B. EXECUTIVE SUMMARY
    # ------------------------------------------------------------------
    story.append(_p("1. Executive Summary", styles["h2"]))
    fill_c, text_c = RISK_PDF_COLORS.get(result.risk_level, (SLATE_BG, TEXT_DARK))
    banner_style = ParagraphStyle("banner_dyn", parent=styles["banner"], textColor=text_c)
    banner_tbl = Table([[_p(f"ASSESSMENT STATUS: {result.risk_label}", banner_style)]], colWidths=[avail_w])
    banner_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), fill_c),
                ("BOX", (0, 0), (-1, -1), 1.0, text_c),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(banner_tbl)
    story.append(Spacer(1, 4 * mm))
    story.append(
        _styled_kv_table(
            [
                ("Contaminant Name", inp.contaminant_name),
                ("Measured Concentration", f"{inp.concentration:g} {inp.concentration_unit}"),
                ("Exposure Pathway", inp.exposure_pathway),
                ("Exposure Duration", f"{inp.exposure_duration:g} {inp.duration_unit} ({ind.duration_classification})"),
                ("Affected Medium", inp.affected_medium),
                ("Assessment Status", result.risk_label),
            ],
            styles,
            [56 * mm, avail_w - 56 * mm],
        )
    )
    story.append(Spacer(1, 3 * mm))
    story.append(_p(result.explanation, styles["body"]))

    # ------------------------------------------------------------------
    # C. CONTAMINATION INFORMATION
    # ------------------------------------------------------------------
    story.append(_p("2. Contamination Information (Case-Study Inputs)", styles["h2"]))
    story.append(
        _styled_kv_table(
            [
                ("1. Contaminant", inp.contaminant_name),
                ("2. Original Concentration & Unit", f"{inp.concentration:g} {inp.concentration_unit}"),
                ("Normalized Concentration", f"{ind.normalized_concentration:g} {ind.normalized_unit}"),
                ("3. Exposure Pathway", inp.exposure_pathway),
                ("4. Original Exposure Duration", f"{inp.exposure_duration:g} {inp.duration_unit}"),
                ("Normalized Exposure Duration", f"{ind.exposure_duration_days:g} days ({ind.duration_classification})"),
                ("5. Affected Medium", inp.affected_medium),
                ("Pathway-Medium Compatibility", ind.pathway_medium_compatibility),
                ("Case Notes", inp.notes or "None provided"),
            ],
            styles,
            [62 * mm, avail_w - 62 * mm],
        )
    )

    # ------------------------------------------------------------------
    # D. EXPOSURE ASSESSMENT
    # ------------------------------------------------------------------
    story.append(_p("3. Exposure Assessment & Parameter Attribution", styles["h2"]))
    detail = ind.exposure_parameters_detail or {}
    sources = detail.get("parameter_sources", {})

    def _origin(k: str) -> str:
        s = str(sources.get(k, "Default reference assumption"))
        return "User-Entered" if s.lower().startswith("user-provided") else f"Assumed ({s})"

    exp_rows: list[list[str]] = [
        ["Exposure Pathway", inp.exposure_pathway, "—", "User-Entered"],
        ["Exposure Duration", f"{inp.exposure_duration:g} ({ind.exposure_duration_days:g} days)", inp.duration_unit, "User-Entered"],
    ]
    param_defs = [
        ("body_weight_kg", f"Body Weight ({detail.get('receptor_profile', 'Receptor')})", "kg"),
        ("exposure_frequency_days_year", "Exposure Frequency (EF)", "days/year"),
        ("ingestion_rate", "Intake Rate (IR)", str(detail.get("ingestion_rate_unit", ""))),
        ("inhalation_rate_m3_day", "Inhalation Rate", "m³/day"),
        ("exposure_time_hours_day", "Exposure Time (ET)", "hours/day"),
        ("dermal_surface_area_cm2", "Exposed Skin Area (SA)", "cm²"),
        ("soil_adherence_mg_cm2", "Soil Adherence Factor (AF)", "mg/cm²"),
        ("dermal_abs_fraction", "Dermal Absorption Fraction (ABSd)", "unitless"),
        ("dermal_kp_cm_hr", "Dermal Permeability (Kp)", "cm/hr"),
        ("averaging_time_noncancer_days", "Averaging Time — Non-Cancer (AT_nc)", "days"),
        ("averaging_time_cancer_days", "Averaging Time — Cancer (AT_c)", "days"),
    ]
    for key, label, unit in param_defs:
        val = detail.get(key)
        if val is not None:
            exp_rows.append([label, f"{float(val):g}", unit or "—", _origin(key)])

    story.append(
        _styled_grid_table(
            ["Parameter", "Value", "Unit", "User-Entered vs. Default Attribution"],
            exp_rows,
            styles,
            [52 * mm, 28 * mm, 24 * mm, avail_w - 104 * mm],
        )
    )

    # ------------------------------------------------------------------
    # E. SCIENTIFIC CALCULATIONS
    # ------------------------------------------------------------------
    story.append(_p("4. Scientific Calculations", styles["h2"]))

    # Compute compatible-endpoint HI if all_history_results provided
    hi_text = "Not calculated (single-case report or no additional compatible-endpoint records)."
    hi_val_str = "Not Calculated"
    if ind.screening_hazard_quotient is not None and ind.target_endpoint and all_history_results:
        same_ep = [
            (r.assessment_id, r.inputs.contaminant_name, r.indicators.screening_hazard_quotient, r.indicators.target_endpoint)
            for r in all_history_results
            if r.indicators.target_endpoint == ind.target_endpoint and r.indicators.screening_hazard_quotient is not None
        ]
        if len(same_ep) >= 2:
            groups, _ = calculate_hazard_index(same_ep)
            if groups:
                hi_val_str = f"{groups[0].hazard_index:.4f}"
                hi_text = groups[0].interpretation
    elif ind.screening_hazard_quotient is None:
        hi_text = "Unavailable because no quantitative Hazard Quotient (HQ) could be calculated for this assessment."

    calc_rows: list[list[str]] = []
    # CDI
    if ind.estimated_daily_intake is not None and inp.exposure_pathway != "Inhalation":
        calc_rows.append([
            "Chronic Daily Intake (CDI)",
            ind.formula_noncancer or "CDI = (C x IR x EF x ED) / (BW x AT_nc)",
            ind.substituted_noncancer or f"{ind.estimated_daily_intake:.6g}",
            f"{ind.estimated_daily_intake:.6g}",
            ind.estimated_daily_intake_unit or "mg/kg-day",
        ])
    else:
        reason = "Inhalation pathway uses Exposure Concentration (EC) per US EPA RAGS Part F." if inp.exposure_pathway == "Inhalation" else "Missing pathway exposure parameters."
        calc_rows.append(["Chronic Daily Intake (CDI)", "N/A", reason, "Not Calculated", "—"])

    # ADD / Inhalation EC
    if inp.exposure_pathway == "Inhalation" and ind.inhalation_ec_nc is not None:
        calc_rows.append([
            "Inhalation Exposure Conc. (EC)",
            ind.formula_noncancer or "EC = (C_air x ET x EF x ED) / AT_hours",
            ind.substituted_noncancer or f"{ind.inhalation_ec_nc:.6g}",
            f"{ind.inhalation_ec_nc:.6g}",
            ind.inhalation_ec_nc_unit or "mg/m³",
        ])
    elif ind.estimated_daily_intake is not None:
        dose_lbl = "Dermal Absorbed Dose (DAD)" if inp.exposure_pathway == "Dermal contact" else "Average Daily Dose (ADD)"
        calc_rows.append([
            dose_lbl,
            ind.formula_noncancer,
            ind.substituted_noncancer,
            f"{ind.estimated_daily_intake:.6g}",
            ind.estimated_daily_intake_unit or "mg/kg-day",
        ])
    else:
        calc_rows.append(["Average Daily Dose (ADD)", "N/A", "Missing dermal ABSd/Kp or pathway intake parameters.", "Not Calculated", "—"])

    # LADD
    if ind.ladd is not None:
        calc_rows.append([
            "Lifetime Average Daily Dose (LADD)",
            ind.formula_cancer or "LADD = (C x IR x EF x ED) / (BW x AT_c)",
            ind.substituted_cancer or f"{ind.ladd:.6g}",
            f"{ind.ladd:.6g}",
            ind.ladd_unit or "mg/kg-day",
        ])
    else:
        calc_rows.append(["Lifetime Average Daily Dose (LADD)", "N/A", "Unavailable for this pathway or missing exposure parameters.", "Not Calculated", "—"])

    # HQ
    if ind.screening_hazard_quotient is not None:
        calc_rows.append([
            "Hazard Quotient (HQ)",
            ind.hq_formula or "HQ = ADD / RfD",
            ind.hq_substituted or f"{ind.screening_hazard_quotient:.4f}",
            f"{ind.screening_hazard_quotient:.4f}",
            "Dimensionless",
        ])
    else:
        calc_rows.append([
            "Hazard Quotient (HQ)",
            "HQ = ADD / RfD (or EC / RfC)",
            f"Unavailable: no validated RfD/RfC exists for {inp.contaminant_name} via {inp.exposure_pathway}.",
            "Not Calculated",
            "—",
        ])

    # HI
    calc_rows.append([
        "Hazard Index (HI)",
        "HI = Sum of compatible-endpoint HQs",
        hi_text,
        hi_val_str,
        "Dimensionless" if hi_val_str != "Not Calculated" else "—",
    ])

    # Cancer Risk
    if ind.lifetime_cancer_risk is not None:
        calc_rows.append([
            "Lifetime Cancer Risk (ILCR)",
            ind.cr_formula or "Cancer Risk = LADD x CSF",
            ind.cr_substituted or f"{ind.lifetime_cancer_risk:.3e}",
            f"{ind.lifetime_cancer_risk:.3e}",
            "Lifetime probability",
        ])
    else:
        calc_rows.append([
            "Lifetime Cancer Risk (ILCR)",
            "Cancer Risk = LADD x CSF (or EC x IUR)",
            f"Unavailable: no validated CSF/IUR established for {inp.contaminant_name} via {inp.exposure_pathway}.",
            "Not Calculated",
            "—",
        ])

    story.append(
        _styled_grid_table(
            ["Indicator", "Formula", "Substituted Values / Reason Unavailable", "Result", "Unit"],
            calc_rows,
            styles,
            [34 * mm, 34 * mm, 64 * mm, 24 * mm, avail_w - 156 * mm],
        )
    )

    # ------------------------------------------------------------------
    # F. RISK ASSESSMENT FINDINGS
    # ------------------------------------------------------------------
    findings_block = [
        _p("5. Risk Assessment Findings & Limitations", styles["h2"]),
        _p(f"Final Screening Status: {result.risk_label}", styles["tbl_key"]),
        _p(result.explanation, styles["body"]),
    ]
    if ind.missing_parameters:
        findings_block.append(
            _p(f"Missing Scientific / Exposure Parameters: {'; '.join(ind.missing_parameters)}", styles["muted"])
        )
    findings_block.append(
        _p(
            "Important Limitations: Screening indicators depend on stated default or user-entered exposure assumptions. "
            "HQ is a ratio to a reference benchmark—NOT a probability of illness—and HQ <= 1 does not prove complete safety. "
            "This screening output does not constitute a medical diagnosis or regulatory compliance determination.",
            styles["muted"],
        )
    )
    story.append(KeepTogether(findings_block))

    # ------------------------------------------------------------------
    # G. RECOMMENDATIONS
    # ------------------------------------------------------------------
    story.append(_p("6. Recommendations", styles["h2"]))
    rec_rows = []
    for item in result.precautionary_actions:
        rec_rows.append(["Precautionary Action", item])
    for item in result.further_investigation:
        rec_rows.append(["Further Investigation", item])
    if rec_rows:
        story.append(_styled_grid_table(["Category", "Recommended Action"], rec_rows, styles, [42 * mm, avail_w - 42 * mm]))

    # ------------------------------------------------------------------
    # H. SCIENTIFIC REFERENCES
    # ------------------------------------------------------------------
    story.append(_p("7. Scientific References", styles["h2"]))
    ref_rows = _collect_scientific_references(result, ref_mgr=ref_mgr)
    if ref_rows:
        story.append(
            _styled_grid_table(
                ["Organization", "Reference Document", "Reference Value", "Source Information", "Date"],
                ref_rows,
                styles,
                [26 * mm, 46 * mm, 34 * mm, 52 * mm, avail_w - 158 * mm],
            )
        )
    else:
        story.append(
            _p(
                f"No validated chemical-specific toxicity or environmental reference values were available in the local "
                f"toxicity database for '{inp.contaminant_name}' under these case conditions. No reference values were invented.",
                styles["body"],
            )
        )

    # ------------------------------------------------------------------
    # I. DISCLAIMER
    # ------------------------------------------------------------------
    story.append(Spacer(1, 5 * mm))
    story.append(_p("8. Disclaimer", styles["h2"]))
    disc_box = Table([[_p(DISCLAIMER_TEXT, styles["disclaimer"])]], colWidths=[avail_w])
    disc_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SLATE_BG),
                ("BOX", (0, 0), (-1, -1), 0.8, NAVY),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story.append(disc_box)

    doc.build(story, canvasmaker=_NumberedReportCanvas)
    return buffer.getvalue()
