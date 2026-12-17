"""Report formatting, ReportLab PDF delegation, and 5-sheet Excel export utilities."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Iterable, Optional

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from risk_engine.risk_calculations import calculate_hazard_index
from src.models import AssessmentResult
from src.pdf_report import _collect_scientific_references, build_reportlab_pdf_bytes
from src.reference_data import ReferenceDataManager


def results_to_summary_dataframe(results: Iterable[AssessmentResult]) -> pd.DataFrame:
    """Convert assessment results into a clean summary Pandas DataFrame."""
    rows: list[dict] = []
    for res in results:
        ind = res.indicators
        inp = res.inputs
        date_part = res.timestamp[:10] if len(res.timestamp) >= 10 else res.timestamp
        time_part = res.timestamp[11:19] if len(res.timestamp) >= 19 else ""
        rows.append(
            {
                "Assessment ID": res.assessment_id,
                "Timestamp (UTC)": res.timestamp,
                "Assessment Date": date_part,
                "Assessment Time (UTC)": time_part,
                "Sample Demo": "Yes (Illustrative)" if inp.is_sample_demo else "No",
                "Contaminant": inp.contaminant_name,
                "Concentration": inp.concentration,
                "Unit": inp.concentration_unit,
                "Normalized Concentration": ind.normalized_concentration,
                "Normalized Unit": ind.normalized_unit,
                "Exposure Pathway": inp.exposure_pathway,
                "Exposure Duration": inp.exposure_duration,
                "Duration Unit": inp.duration_unit,
                "Duration (Days)": ind.exposure_duration_days,
                "Duration Category": ind.duration_classification,
                "Affected Medium": inp.affected_medium,
                "Pathway-Medium Compatibility": ind.pathway_medium_compatibility,
                "Reference Guideline": ind.reference_guideline_value,
                "Guideline Unit": ind.reference_guideline_unit,
                "Guideline Ratio (C/Benchmark)": ind.guideline_ratio,
                "Estimated Daily Intake (ADD)": ind.estimated_daily_intake,
                "ADD Unit": ind.estimated_daily_intake_unit,
                "Lifetime Average Daily Dose (LADD)": ind.ladd,
                "LADD Unit": ind.ladd_unit,
                "Inhalation EC (Non-Cancer)": ind.inhalation_ec_nc,
                "Inhalation EC Unit": ind.inhalation_ec_nc_unit,
                "Reference Dose (RfD/RfC)": ind.reference_dose_rfd,
                "RfD/RfC Unit": ind.reference_dose_unit,
                "Screening Hazard Quotient (HQ)": ind.screening_hazard_quotient,
                "Cancer Slope / IUR": ind.cancer_slope_factor,
                "Cancer Slope Unit": ind.cancer_slope_unit,
                "Lifetime Cancer Risk (ILCR)": ind.lifetime_cancer_risk,
                "Target Endpoint": ind.target_endpoint,
                "Formula Identifiers": ", ".join(ind.formula_ids),
                "Reference DB Version": ind.reference_db_version,
                "Risk Level": res.risk_level,
                "Risk Classification": res.risk_label,
            }
        )
    return pd.DataFrame(rows)


def _parse_excel_datetime(ts_iso: str) -> object:
    try:
        dt = datetime.fromisoformat(ts_iso)
        return dt.replace(tzinfo=None)
    except ValueError:
        return ts_iso


def _build_exposure_param_rows(results: list[AssessmentResult]) -> list[dict]:
    rows: list[dict] = []
    for res in results:
        inp = res.inputs
        ind = res.indicators
        detail = ind.exposure_parameters_detail or {}
        sources = detail.get("parameter_sources", {})

        rows.append(
            {
                "Assessment ID": res.assessment_id,
                "Parameter Name": "Exposure Pathway",
                "Parameter Value": inp.exposure_pathway,
                "Measurement Unit": "—",
                "Source of Parameter": "Case Study Form Input",
                "Entry Type (User-Entered or Assumed)": "User-Entered",
            }
        )
        rows.append(
            {
                "Assessment ID": res.assessment_id,
                "Parameter Name": "Exposure Duration",
                "Parameter Value": inp.exposure_duration,
                "Measurement Unit": inp.duration_unit,
                "Source of Parameter": "Case Study Form Input",
                "Entry Type (User-Entered or Assumed)": "User-Entered",
            }
        )

        defs = [
            ("body_weight_kg", f"Body Weight ({detail.get('receptor_profile', 'Receptor')})", "kg"),
            ("exposure_frequency_days_year", "Exposure Frequency (EF)", "days/year"),
            ("ingestion_rate", "Intake Rate (IR)", str(detail.get("ingestion_rate_unit", ""))),
            ("inhalation_rate_m3_day", "Inhalation Rate", "m³/day"),
            ("exposure_time_hours_day", "Exposure Time (ET)", "hours/day"),
            ("dermal_surface_area_cm2", "Exposed Skin Surface Area (SA)", "cm²"),
            ("soil_adherence_mg_cm2", "Soil-to-Skin Adherence Factor (AF)", "mg/cm²"),
            ("dermal_abs_fraction", "Dermal Absorption Fraction (ABSd)", "unitless"),
            ("dermal_kp_cm_hr", "Dermal Permeability Coefficient (Kp)", "cm/hr"),
            ("averaging_time_noncancer_days", "Averaging Time — Non-Cancer (AT_nc)", "days"),
            ("averaging_time_cancer_days", "Averaging Time — Lifetime Cancer (AT_c)", "days"),
        ]
        for key, label, unit in defs:
            val = detail.get(key)
            if val is not None:
                src = str(sources.get(key, "Reference Default"))
                entry_type = "User-Entered" if src.lower().startswith("user-provided") else "Assumed"
                rows.append(
                    {
                        "Assessment ID": res.assessment_id,
                        "Parameter Name": label,
                        "Parameter Value": float(val),
                        "Measurement Unit": unit or "—",
                        "Source of Parameter": src,
                        "Entry Type (User-Entered or Assumed)": entry_type,
                    }
                )
    return rows


def _build_calculation_rows(
    results: list[AssessmentResult],
    all_history: list[AssessmentResult],
) -> list[dict]:
    # Precompute compatible-endpoint Hazard Index once in O(N) instead of per-record O(N^2)
    hi_by_endpoint: dict[str, tuple[float, str]] = {}
    if len(all_history) >= 2:
        groups, _ = calculate_hazard_index(
            [
                (
                    r.assessment_id,
                    r.inputs.contaminant_name,
                    r.indicators.screening_hazard_quotient,
                    r.indicators.target_endpoint,
                )
                for r in all_history
            ]
        )
        for g in groups:
            hi_by_endpoint[g.target_endpoint] = (g.hazard_index, g.interpretation)

    rows: list[dict] = []
    for res in results:
        inp = res.inputs
        ind = res.indicators

        # CDI
        if ind.estimated_daily_intake is not None and inp.exposure_pathway != "Inhalation":
            rows.append(
                {
                    "Assessment ID": res.assessment_id,
                    "Indicator Name": "Chronic Daily Intake (CDI)",
                    "Formula": ind.formula_noncancer,
                    "Input Values": ind.substituted_noncancer,
                    "Calculated Result": ind.estimated_daily_intake,
                    "Measurement Unit": ind.estimated_daily_intake_unit or "mg/kg-day",
                    "Interpretation": "Time-weighted daily intake over the exposure duration.",
                    "Calculation Status": "Calculated",
                }
            )
        else:
            reason = (
                "Inhalation uses Exposure Concentration (EC) per US EPA RAGS Part F."
                if inp.exposure_pathway == "Inhalation"
                else "Missing required pathway exposure parameters."
            )
            rows.append(
                {
                    "Assessment ID": res.assessment_id,
                    "Indicator Name": "Chronic Daily Intake (CDI)",
                    "Formula": "CDI = (C × IR × EF × ED) / (BW × AT_nc)",
                    "Input Values": "—",
                    "Calculated Result": None,
                    "Measurement Unit": "mg/kg-day",
                    "Interpretation": reason,
                    "Calculation Status": "Unavailable",
                }
            )

        # ADD / DAD / EC
        if inp.exposure_pathway == "Inhalation" and ind.inhalation_ec_nc is not None:
            rows.append(
                {
                    "Assessment ID": res.assessment_id,
                    "Indicator Name": "Inhalation Exposure Concentration (EC)",
                    "Formula": ind.formula_noncancer,
                    "Input Values": ind.substituted_noncancer,
                    "Calculated Result": ind.inhalation_ec_nc,
                    "Measurement Unit": ind.inhalation_ec_nc_unit or "mg/m³",
                    "Interpretation": "Airborne exposure concentration used with RfC.",
                    "Calculation Status": "Calculated",
                }
            )
        elif ind.estimated_daily_intake is not None:
            lbl = "Dermal Absorbed Dose (DAD)" if inp.exposure_pathway == "Dermal contact" else "Average Daily Dose (ADD)"
            rows.append(
                {
                    "Assessment ID": res.assessment_id,
                    "Indicator Name": lbl,
                    "Formula": ind.formula_noncancer,
                    "Input Values": ind.substituted_noncancer,
                    "Calculated Result": ind.estimated_daily_intake,
                    "Measurement Unit": ind.estimated_daily_intake_unit or "mg/kg-day",
                    "Interpretation": "Pathway-specific daily dose per kg body weight.",
                    "Calculation Status": "Calculated",
                }
            )
        else:
            rows.append(
                {
                    "Assessment ID": res.assessment_id,
                    "Indicator Name": "Average Daily Dose (ADD)",
                    "Formula": "Route-specific dose equation",
                    "Input Values": "—",
                    "Calculated Result": None,
                    "Measurement Unit": "mg/kg-day",
                    "Interpretation": "Missing chemical-specific dermal (ABSd/Kp) or intake parameters.",
                    "Calculation Status": "Unavailable",
                }
            )

        # LADD
        rows.append(
            {
                "Assessment ID": res.assessment_id,
                "Indicator Name": "Lifetime Average Daily Dose (LADD)",
                "Formula": ind.formula_cancer or "LADD = (C × IR × EF × ED) / (BW × AT_c)",
                "Input Values": ind.substituted_cancer or "—",
                "Calculated Result": ind.ladd,
                "Measurement Unit": ind.ladd_unit or "mg/kg-day",
                "Interpretation": (
                    "70-year lifetime averaged daily intake."
                    if ind.ladd is not None
                    else "Unavailable for this pathway or missing exposure parameters."
                ),
                "Calculation Status": "Calculated" if ind.ladd is not None else "Unavailable",
            }
        )

        # HQ
        hq_interp = (
            (
                "HQ <= 1: Does not exceed reference dose under stated assumptions (not proof of complete safety)."
                if ind.screening_hazard_quotient <= 1.0
                else "HQ > 1: Exceeds reference dose under stated assumptions; warrants further evaluation."
            )
            if ind.screening_hazard_quotient is not None
            else f"No validated RfD/RfC established for {inp.contaminant_name} via {inp.exposure_pathway}."
        )
        rows.append(
            {
                "Assessment ID": res.assessment_id,
                "Indicator Name": "Hazard Quotient (HQ)",
                "Formula": ind.hq_formula or "HQ = ADD / RfD (or EC / RfC)",
                "Input Values": ind.hq_substituted or "—",
                "Calculated Result": ind.screening_hazard_quotient,
                "Measurement Unit": "Dimensionless",
                "Interpretation": hq_interp,
                "Calculation Status": "Calculated" if ind.screening_hazard_quotient is not None else "Unavailable",
            }
        )

        # Compatible-endpoint HI (from precomputed endpoint map)
        hi_val = None
        hi_interp = "Single-case record or no additional compatible-endpoint assessments."
        if ind.screening_hazard_quotient is not None and ind.target_endpoint:
            if ind.target_endpoint in hi_by_endpoint:
                hi_val, hi_interp = hi_by_endpoint[ind.target_endpoint]
        elif ind.screening_hazard_quotient is None:
            hi_interp = "Unavailable because no quantitative HQ was calculated."

        rows.append(
            {
                "Assessment ID": res.assessment_id,
                "Indicator Name": "Hazard Index (HI)",
                "Formula": "HI = Sum of compatible-endpoint HQs",
                "Input Values": ind.target_endpoint or "—",
                "Calculated Result": hi_val,
                "Measurement Unit": "Dimensionless",
                "Interpretation": hi_interp,
                "Calculation Status": "Calculated" if hi_val is not None else "Unavailable",
            }
        )

        # Cancer Risk
        cr_interp = (
            (
                "Below US EPA 1E-6 target."
                if ind.lifetime_cancer_risk < 1e-6
                else ("Within US EPA 1E-6 to 1E-4 management range." if ind.lifetime_cancer_risk <= 1e-4 else "Exceeds US EPA 1E-4 upper target.")
            )
            if ind.lifetime_cancer_risk is not None
            else f"No validated CSF/IUR established for {inp.contaminant_name} via {inp.exposure_pathway}."
        )
        rows.append(
            {
                "Assessment ID": res.assessment_id,
                "Indicator Name": "Lifetime Cancer Risk (ILCR)",
                "Formula": ind.cr_formula or "Cancer Risk = LADD × CSF (or EC × IUR)",
                "Input Values": ind.cr_substituted or "—",
                "Calculated Result": ind.lifetime_cancer_risk,
                "Measurement Unit": "Lifetime probability",
                "Interpretation": cr_interp,
                "Calculation Status": "Calculated" if ind.lifetime_cancer_risk is not None else "Unavailable",
            }
        )
    return rows


def _build_reference_rows(
    results: list[AssessmentResult],
    ref_mgr: Optional[ReferenceDataManager] = None,
) -> list[dict]:
    mgr = ref_mgr or ReferenceDataManager()
    rows: list[dict] = []
    for res in results:
        raw_refs = _collect_scientific_references(res, ref_mgr=mgr)
        for org, doc, val_str, src_info, pub_date in raw_refs:
            # Split numeric value and unit cleanly when formatted as "0.01 mg/L (note)"
            parts = val_str.split(" ", 2)
            ref_val: object = val_str
            ref_unit = ""
            if len(parts) >= 2:
                try:
                    ref_val = float(parts[0])
                    ref_unit = " ".join(parts[1:])
                except ValueError:
                    ref_val = val_str
            rows.append(
                {
                    "Assessment ID": res.assessment_id,
                    "Contaminant": res.inputs.contaminant_name,
                    "Reference Organization": org,
                    "Reference Document": doc,
                    "Reference Value": ref_val,
                    "Reference Units": ref_unit or "—",
                    "Source Information": src_info,
                    "Publication / Revision Date": pub_date,
                }
            )
    return rows


def _safe_excel_value(val: object) -> object:
    """Neutralize Excel formula injection (CWE-1236) on user-supplied string cells."""
    if isinstance(val, str):
        stripped = val.lstrip()
        if stripped and stripped[0] in {"=", "+", "-", "@", "\t", "\r"}:
            return f"'{val}"
    return val


def generate_excel_bytes(
    results: list[AssessmentResult],
    all_history_results: Optional[list[AssessmentResult]] = None,
    ref_mgr: Optional[ReferenceDataManager] = None,
) -> bytes:
    """Generate a professionally formatted 5-sheet Excel (.xlsx) workbook."""
    mgr = ref_mgr or ReferenceDataManager()
    wb = Workbook()
    ws_summary = wb.active
    ws_summary.title = "Assessment Summary"
    ws_params = wb.create_sheet("Exposure Parameters")
    ws_calc = wb.create_sheet("Calculation Results")
    ws_refs = wb.create_sheet("Scientific References")
    ws_history = wb.create_sheet("Assessment History")

    history_pool = all_history_results if all_history_results is not None else results

    # Sheet 1: Assessment Summary
    s1_cols = [
        "Assessment ID",
        "Date and Time",
        "Contaminant",
        "Concentration",
        "Concentration Unit",
        "Exposure Pathway",
        "Exposure Duration",
        "Duration Unit",
        "Affected Medium",
        "Assessment Status",
    ]
    s1_rows = [
        {
            "Assessment ID": r.assessment_id,
            "Date and Time": _parse_excel_datetime(r.timestamp),
            "Contaminant": r.inputs.contaminant_name,
            "Concentration": r.inputs.concentration,
            "Concentration Unit": r.inputs.concentration_unit,
            "Exposure Pathway": r.inputs.exposure_pathway,
            "Exposure Duration": r.inputs.exposure_duration,
            "Duration Unit": r.inputs.duration_unit,
            "Affected Medium": r.inputs.affected_medium,
            "Assessment Status": r.risk_label,
        }
        for r in results
    ]
    df_s1 = pd.DataFrame(s1_rows, columns=s1_cols)
    _write_styled_sheet(
        ws_summary,
        "SHEET 1 — Environmental Risk Assessment Summary",
        df_s1,
        date_cols={"Date and Time"},
        num_cols={"Concentration", "Exposure Duration"},
        status_col="Assessment Status",
    )

    # Sheet 2: Exposure Parameters
    s2_cols = [
        "Assessment ID",
        "Parameter Name",
        "Parameter Value",
        "Measurement Unit",
        "Source of Parameter",
        "Entry Type (User-Entered or Assumed)",
    ]
    df_s2 = pd.DataFrame(_build_exposure_param_rows(results), columns=s2_cols)
    _write_styled_sheet(
        ws_params,
        "SHEET 2 — Exposure Parameters & Assumption Attribution",
        df_s2,
        num_cols={"Parameter Value"},
    )

    # Sheet 3: Calculation Results
    s3_cols = [
        "Assessment ID",
        "Indicator Name",
        "Formula",
        "Input Values",
        "Calculated Result",
        "Measurement Unit",
        "Interpretation",
        "Calculation Status",
    ]
    df_s3 = pd.DataFrame(_build_calculation_rows(results, history_pool), columns=s3_cols)
    _write_styled_sheet(
        ws_calc,
        "SHEET 3 — Scientific Calculation Results",
        df_s3,
        sci_cols={"Calculated Result"},
        wrap=True,
    )

    # Sheet 4: Scientific References
    s4_cols = [
        "Assessment ID",
        "Contaminant",
        "Reference Organization",
        "Reference Document",
        "Reference Value",
        "Reference Units",
        "Source Information",
        "Publication / Revision Date",
    ]
    df_s4 = pd.DataFrame(_build_reference_rows(results, ref_mgr=mgr), columns=s4_cols)
    _write_styled_sheet(
        ws_refs,
        "SHEET 4 — Traceable Scientific References",
        df_s4,
        num_cols={"Reference Value"},
        wrap=True,
    )

    # Sheet 5: Assessment History
    s5_cols = [
        "Assessment ID",
        "Date and Time",
        "Contaminant",
        "Original Concentration",
        "Concentration Unit",
        "Exposure Pathway",
        "Original Duration",
        "Duration Unit",
        "Affected Medium",
        "Normalized Concentration",
        "Normalized Unit",
        "Duration (Days)",
        "ADD / CDI (mg/kg-day)",
        "LADD (mg/kg-day)",
        "Hazard Quotient (HQ)",
        "Lifetime Cancer Risk (ILCR)",
        "Assessment Status",
    ]
    s5_rows = [
        {
            "Assessment ID": r.assessment_id,
            "Date and Time": _parse_excel_datetime(r.timestamp),
            "Contaminant": r.inputs.contaminant_name,
            "Original Concentration": r.inputs.concentration,
            "Concentration Unit": r.inputs.concentration_unit,
            "Exposure Pathway": r.inputs.exposure_pathway,
            "Original Duration": r.inputs.exposure_duration,
            "Duration Unit": r.inputs.duration_unit,
            "Affected Medium": r.inputs.affected_medium,
            "Normalized Concentration": r.indicators.normalized_concentration,
            "Normalized Unit": r.indicators.normalized_unit,
            "Duration (Days)": r.indicators.exposure_duration_days,
            "ADD / CDI (mg/kg-day)": r.indicators.estimated_daily_intake,
            "LADD (mg/kg-day)": r.indicators.ladd,
            "Hazard Quotient (HQ)": r.indicators.screening_hazard_quotient,
            "Lifetime Cancer Risk (ILCR)": r.indicators.lifetime_cancer_risk,
            "Assessment Status": r.risk_label,
        }
        for r in history_pool
    ]
    df_s5 = pd.DataFrame(s5_rows, columns=s5_cols)
    _write_styled_sheet(
        ws_history,
        "SHEET 5 — Complete Local Assessment History (Original Inputs & Calculated Results)",
        df_s5,
        date_cols={"Date and Time"},
        num_cols={"Original Concentration", "Original Duration", "Normalized Concentration", "Duration (Days)", "Hazard Quotient (HQ)"},
        sci_cols={"ADD / CDI (mg/kg-day)", "LADD (mg/kg-day)", "Lifetime Cancer Risk (ILCR)"},
        status_col="Assessment Status",
    )

    output = BytesIO()
    wb.save(output)
    return output.getvalue()


def _write_styled_sheet(
    ws,
    sheet_title: str,
    df: pd.DataFrame,
    date_cols: Optional[set[str]] = None,
    num_cols: Optional[set[str]] = None,
    sci_cols: Optional[set[str]] = None,
    status_col: Optional[str] = None,
    wrap: bool = False,
) -> None:
    """Write a DataFrame with title row, bold frozen headers, filters, borders, and conditional formatting."""
    date_cols = date_cols or set()
    num_cols = num_cols or set()
    sci_cols = sci_cols or set()
    headers = list(df.columns)
    num_c = max(len(headers), 1)

    title_font = Font(name="Calibri", size=13, bold=True, color="0F2942")
    title_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    header_fill = PatternFill(start_color="0F2942", end_color="0F2942", fill_type="solid")
    header_font = Font(name="Calibri", size=10.5, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="1E293B")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    # Row 1: Worksheet title
    ws.cell(row=1, column=1, value=sheet_title)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=num_c)
    for col_idx in range(1, num_c + 1):
        c = ws.cell(row=1, column=col_idx)
        c.font = title_font
        c.fill = title_fill
        c.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 24
    ws.row_dimensions[2].height = 8

    # Row 3: Column headers
    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
    ws.row_dimensions[3].height = 28

    # Rows 4+: Data rows with single-pass width tracking and CWE-1236 formula sanitization
    col_widths = [len(str(h)) for h in headers]
    for row_offset, row_vals in enumerate(df.itertuples(index=False, name=None), start=4):
        for col_idx, (col_name, val) in enumerate(zip(headers, row_vals), start=1):
            clean_val = None if pd.isna(val) else _safe_excel_value(val)
            cell = ws.cell(row=row_offset, column=col_idx, value=clean_val)
            cell.font = body_font
            cell.border = thin_border
            cell.alignment = Alignment(vertical="top", wrap_text=wrap)
            if clean_val is not None:
                col_widths[col_idx - 1] = max(col_widths[col_idx - 1], min(len(str(clean_val)), 50))
                if col_name in date_cols and isinstance(clean_val, datetime):
                    cell.number_format = "yyyy-mm-dd hh:mm:ss"
                elif col_name in sci_cols and isinstance(clean_val, (int, float)):
                    cell.number_format = "0.00E+00"
                elif col_name in num_cols and isinstance(clean_val, (int, float)):
                    cell.number_format = "0.0000"

    last_row = max(3, 3 + len(df))
    ws.freeze_panes = "A4"
    ws.auto_filter.ref = f"A3:{get_column_letter(num_c)}{last_row}"

    # Conditional formatting for Assessment Status column
    if status_col and status_col in headers and len(df) > 0:
        s_col_letter = get_column_letter(headers.index(status_col) + 1)
        rng = f"{s_col_letter}4:{s_col_letter}{last_row}"
        rules = [
            ('"Preliminary Screening Concern: Low"', "DCFCE7", "14532D"),
            ('"Preliminary Screening Concern: Moderate"', "FEF9C3", "713F12"),
            ('"Preliminary Screening Concern: High"', "FEE2E2", "7F1D1D"),
            ('"Insufficient Scientific Data"', "F1F5F9", "334155"),
            ('"Further Investigation Required"', "E0F2FE", "0C4A6E"),
        ]
        for formula_val, fill_hex, font_hex in rules:
            ws.conditional_formatting.add(
                rng,
                CellIsRule(
                    operator="equal",
                    formula=[formula_val],
                    fill=PatternFill(start_color=fill_hex, end_color=fill_hex, fill_type="solid"),
                    font=Font(name="Calibri", size=10, bold=True, color=font_hex),
                ),
            )

    for col_idx, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = max(width + 4, 14)


def generate_pdf_bytes(
    result: AssessmentResult,
    all_history_results: Optional[list[AssessmentResult]] = None,
    ref_mgr: Optional[ReferenceDataManager] = None,
) -> bytes:
    """Render a structured, ReportLab-generated single-case PDF assessment report."""
    return build_reportlab_pdf_bytes(
        result=result,
        all_history_results=all_history_results,
        ref_mgr=ref_mgr,
    )


DEFAULT_REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"


def save_report_file(
    filename: str,
    content: bytes,
    reports_dir: Optional[Path] = None,
) -> Optional[Path]:
    """Save a generated PDF or Excel report safely into the dedicated local reports directory."""
    safe_name = Path(filename).name.strip()
    if not safe_name or not content:
        return None
    target_dir = Path(reports_dir) if reports_dir else DEFAULT_REPORTS_DIR
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / safe_name
        tmp_path = target_dir / f".{safe_name}.tmp"
        tmp_path.write_bytes(content)
        tmp_path.replace(target_path)
        return target_path
    except OSError:
        return None


try:
    import streamlit as st

    @st.cache_data(show_spinner=False)
    def _cached_pdf_impl(
        target_json: str,
        history_sig: tuple[tuple[str, str], ...],
        _results: list[AssessmentResult],
        _history: list[AssessmentResult],
    ) -> bytes:
        return generate_pdf_bytes(_results[0], all_history_results=_history)

    @st.cache_data(show_spinner=False)
    def _cached_excel_impl(
        target_ids: tuple[str, ...],
        history_sig: tuple[tuple[str, str], ...],
        _results: list[AssessmentResult],
        _history: list[AssessmentResult],
    ) -> bytes:
        return generate_excel_bytes(_results, all_history_results=_history)

    def get_cached_pdf_bytes(
        result: AssessmentResult,
        all_history_results: Optional[list[AssessmentResult]] = None,
    ) -> bytes:
        hist = all_history_results if all_history_results is not None else [result]
        sig = tuple((r.assessment_id, r.timestamp) for r in hist)
        return _cached_pdf_impl(f"{result.assessment_id}:{result.timestamp}", sig, [result], hist)

    def get_cached_excel_bytes(
        results: list[AssessmentResult],
        all_history_results: Optional[list[AssessmentResult]] = None,
    ) -> bytes:
        hist = all_history_results if all_history_results is not None else results
        t_ids = tuple(r.assessment_id for r in results)
        sig = tuple((r.assessment_id, r.timestamp) for r in hist)
        return _cached_excel_impl(t_ids, sig, results, hist)

except Exception:  # pragma: no cover - non-Streamlit fallback
    def get_cached_pdf_bytes(
        result: AssessmentResult,
        all_history_results: Optional[list[AssessmentResult]] = None,
    ) -> bytes:
        return generate_pdf_bytes(result, all_history_results=all_history_results)

    def get_cached_excel_bytes(
        results: list[AssessmentResult],
        all_history_results: Optional[list[AssessmentResult]] = None,
    ) -> bytes:
        return generate_excel_bytes(results, all_history_results=all_history_results)
