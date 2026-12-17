"""Professional Assessment Results module with indicator cards, Plotly charts, and plain-language explanations."""

from __future__ import annotations

import html
from typing import Callable

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from risk_engine.risk_calculations import calculate_hazard_index
from src.models import (
    RISK_LEVEL_HIGH,
    RISK_LEVEL_INVESTIGATION,
    RISK_LEVEL_LOW,
    RISK_LEVEL_MODERATE,
    AssessmentResult,
)
from src.reference_data import ReferenceDataManager
from src.reporting import get_cached_excel_bytes, get_cached_pdf_bytes, save_report_file
from src.storage import AssessmentStorage
from src.ui.styles import (
    ACCENT_TEAL,
    BORDER_COLOR,
    PRIMARY_DARK_BLUE,
    format_assessment_option,
    format_timestamp_utc,
    render_page_header,
    render_risk_banner,
    render_section_title,
)
from src.validation import get_pathway_explanation


def _render_indicator_card(
    title: str,
    value_text: str,
    unit_text: str,
    status_text: str,
    interpretation: str,
    accent: str = ACCENT_TEAL,
    available: bool = True,
) -> None:
    """Render a structured individual card for a calculated or unavailable exposure/risk indicator."""
    bg = "#FFFFFF" if available else "#F8FAFC"
    badge_bg = "#E6FFFA" if available else "#E2E8F0"
    badge_fg = "#0F766E" if available else "#475569"
    val_color = PRIMARY_DARK_BLUE if available else "#64748B"

    st.markdown(
        f"""
        <div style="
            background-color: {bg};
            border: 1px solid {BORDER_COLOR};
            border-top: 4px solid {accent if available else '#94A3B8'};
            border-radius: 10px;
            padding: 0.9rem 1.05rem;
            margin-bottom: 0.75rem;
            min-height: 168px;
        ">
            <div style="display: flex; justify-content: space-between; align-items: center; gap: 0.5rem;">
                <span style="font-size: 0.85rem; font-weight: 700; color: {PRIMARY_DARK_BLUE};">
                    {html.escape(title)}
                </span>
                <span style="background: {badge_bg}; color: {badge_fg}; font-size: 0.72rem;
                             font-weight: 700; padding: 0.15rem 0.45rem; border-radius: 999px;">
                    {html.escape(status_text)}
                </span>
            </div>
            <div style="font-size: 1.45rem; font-weight: 700; color: {val_color}; margin-top: 0.45rem;">
                {html.escape(value_text)}
            </div>
            <div style="font-size: 0.78rem; font-weight: 600; color: #64748B; margin-bottom: 0.4rem;">
                Unit: {html.escape(unit_text)}
            </div>
            <div style="font-size: 0.81rem; color: #334155; line-height: 1.38;">
                {html.escape(interpretation)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _status_meaning_notes(res: AssessmentResult) -> tuple[str, str]:
    """Return plain-language explanations of what the status means and does not mean."""
    lvl = res.risk_level
    if lvl == RISK_LEVEL_LOW:
        return (
            "Calculated exposure indicators fall below preliminary screening thresholds under the stated default or user-provided assumptions.",
            "It does NOT prove the contaminant is completely harmless, nor does it replace accredited laboratory verification or medical evaluation.",
        )
    if lvl == RISK_LEVEL_MODERATE:
        return (
            "Estimated screening ratios fall in an intermediate range (e.g., 0.5 < HQ ≤ 1.0 or cancer risk 1E-6 to 1E-4), suggesting closer review is prudent.",
            "It does NOT indicate confirmed illness or a regulatory violation; site-specific frequency, intake, and speciation should be verified.",
        )
    if lvl == RISK_LEVEL_HIGH:
        return (
            "Estimated exposure exceeds the selected toxicity reference value (HQ > 1.0) or upper cancer-risk benchmark (> 1E-4) under stated assumptions.",
            "It is NOT a clinical diagnosis of disease; HQ is a screening ratio, not a probability of illness.",
        )
    if lvl == RISK_LEVEL_INVESTIGATION:
        return (
            "The measured concentration meets or exceeds a published environmental medium guideline while dose-based HQ remains ≤ 1.0 under current defaults.",
            "It does NOT confirm toxicity or regulatory non-compliance on its own, but signals that site conditions warrant further review.",
        )
    return (
        "Required route-specific toxicity benchmarks (e.g., RfD, RfC, CSF, IUR) or chemical-specific exposure factors are unavailable in the reference database.",
        "It does NOT mean the contaminant is safe or unsafe—it prevents inventing unverified quantitative risk numbers.",
    )


def _build_exposure_analysis_rows(res: AssessmentResult) -> list[dict[str, str]]:
    """Build an explicit table separating user-provided values from scientific defaults."""
    detail = res.indicators.exposure_parameters_detail or {}
    sources: dict[str, str] = detail.get("parameter_sources", {})
    inp = res.inputs

    def _origin(key: str, fallback: str = "Reference Default") -> str:
        src = str(sources.get(key, fallback))
        if src.lower().startswith("user-provided"):
            return "User-Entered Override"
        return src

    rows: list[dict[str, str]] = [
        {
            "Parameter": "Exposure Pathway",
            "Value": inp.exposure_pathway,
            "Unit": "—",
            "Source / Attribution": "User-Entered Case Input",
        },
        {
            "Parameter": "Exposure Duration",
            "Value": f"{inp.exposure_duration:g} ({res.indicators.exposure_duration_days:g} days)",
            "Unit": inp.duration_unit,
            "Source / Attribution": "User-Entered Case Input",
        },
    ]

    if detail.get("body_weight_kg") is not None:
        rows.append(
            {
                "Parameter": f"Body Weight ({detail.get('receptor_profile', 'Receptor')})",
                "Value": f"{float(detail['body_weight_kg']):g}",
                "Unit": "kg",
                "Source / Attribution": _origin("body_weight_kg"),
            }
        )
    if detail.get("exposure_frequency_days_year") is not None:
        rows.append(
            {
                "Parameter": "Exposure Frequency (EF)",
                "Value": f"{float(detail['exposure_frequency_days_year']):g}",
                "Unit": "days/year",
                "Source / Attribution": _origin("exposure_frequency_days_year"),
            }
        )
    if detail.get("ingestion_rate") is not None:
        rows.append(
            {
                "Parameter": "Intake Rate (IR)",
                "Value": f"{float(detail['ingestion_rate']):g}",
                "Unit": str(detail.get("ingestion_rate_unit", "")),
                "Source / Attribution": _origin("ingestion_rate"),
            }
        )
    if detail.get("inhalation_rate_m3_day") is not None:
        rows.append(
            {
                "Parameter": "Inhalation Rate",
                "Value": f"{float(detail['inhalation_rate_m3_day']):g}",
                "Unit": "m³/day",
                "Source / Attribution": _origin("inhalation_rate_m3_day"),
            }
        )
    if detail.get("exposure_time_hours_day") is not None:
        rows.append(
            {
                "Parameter": "Exposure Time (ET)",
                "Value": f"{float(detail['exposure_time_hours_day']):g}",
                "Unit": "hours/day",
                "Source / Attribution": _origin("exposure_time_hours_day"),
            }
        )
    if detail.get("dermal_surface_area_cm2") is not None:
        rows.append(
            {
                "Parameter": "Exposed Skin Surface Area (SA)",
                "Value": f"{float(detail['dermal_surface_area_cm2']):g}",
                "Unit": "cm²",
                "Source / Attribution": _origin("dermal_surface_area_cm2"),
            }
        )
    if detail.get("soil_adherence_mg_cm2") is not None:
        rows.append(
            {
                "Parameter": "Soil-to-Skin Adherence (AF)",
                "Value": f"{float(detail['soil_adherence_mg_cm2']):g}",
                "Unit": "mg/cm²",
                "Source / Attribution": _origin("soil_adherence_mg_cm2"),
            }
        )
    if detail.get("dermal_abs_fraction") is not None:
        rows.append(
            {
                "Parameter": "Dermal Absorption Fraction (ABSd)",
                "Value": f"{float(detail['dermal_abs_fraction']):g}",
                "Unit": "unitless",
                "Source / Attribution": _origin("dermal_abs_fraction"),
            }
        )
    if detail.get("dermal_kp_cm_hr") is not None:
        rows.append(
            {
                "Parameter": "Dermal Permeability (Kp)",
                "Value": f"{float(detail['dermal_kp_cm_hr']):g}",
                "Unit": "cm/hr",
                "Source / Attribution": _origin("dermal_kp_cm_hr"),
            }
        )
    if detail.get("averaging_time_noncancer_days") is not None:
        rows.append(
            {
                "Parameter": "Averaging Time — Non-Cancer (AT_nc)",
                "Value": f"{float(detail['averaging_time_noncancer_days']):g}",
                "Unit": "days",
                "Source / Attribution": _origin("averaging_time_noncancer_days"),
            }
        )
    if detail.get("averaging_time_cancer_days") is not None:
        rows.append(
            {
                "Parameter": "Averaging Time — Lifetime Cancer (AT_c)",
                "Value": f"{float(detail['averaging_time_cancer_days']):g}",
                "Unit": "days",
                "Source / Attribution": _origin("averaging_time_cancer_days"),
            }
        )
    return rows


def _render_visualizations(
    res: AssessmentResult,
    all_results: list[AssessmentResult],
    hi_value: float | None,
) -> None:
    """Render scientifically meaningful Plotly charts using actual assessment outputs."""
    inp = res.inputs
    ind = res.indicators
    detail = ind.exposure_parameters_detail or {}

    c1, c2 = st.columns(2)

    # A. Exposure Parameter Chart (coherent time-based comparison in days/year or days)
    with c1:
        with st.container(border=True):
            render_section_title(
                "A. Exposure Timeframe Parameters",
                "Actual exposure duration vs. non-cancer averaging window and annual frequency.",
            )
            exp_rows = [
                {
                    "Parameter": "Exposure Duration",
                    "Value": float(ind.exposure_duration_days),
                    "Label": f"{ind.exposure_duration_days:g} days",
                }
            ]
            if detail.get("exposure_frequency_days_year") is not None:
                ef_val = float(detail["exposure_frequency_days_year"])
                exp_rows.append(
                    {
                        "Parameter": "Annual Frequency",
                        "Value": ef_val,
                        "Label": f"{ef_val:g} days/yr",
                    }
                )
            if detail.get("averaging_time_noncancer_days") is not None:
                at_val = float(detail["averaging_time_noncancer_days"])
                exp_rows.append(
                    {
                        "Parameter": "Non-Cancer Averaging Time",
                        "Value": at_val,
                        "Label": f"{at_val:g} days",
                    }
                )
            fig_exp = px.bar(
                pd.DataFrame(exp_rows),
                x="Parameter",
                y="Value",
                text="Label",
                color="Parameter",
                color_discrete_sequence=[PRIMARY_DARK_BLUE, ACCENT_TEAL, "#3B82F6"],
                title=f"Exposure Timeframe Summary ({inp.exposure_pathway})",
            )
            fig_exp.update_layout(
                height=300,
                margin=dict(t=42, b=16, l=12, r=12),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                yaxis=dict(title="Duration / Window (Days or Days/Year)", gridcolor="#E2E8F0"),
                xaxis=dict(title=""),
                showlegend=False,
            )
            fig_exp.update_traces(textposition="outside")
            st.plotly_chart(fig_exp, width="stretch")

    # C. Concentration vs. Medium Reference Benchmark (same normalized unit only)
    with c2:
        with st.container(border=True):
            render_section_title(
                "B. Contaminant Concentration vs. Medium Benchmark",
                f"Normalized concentration in {inp.affected_medium} ({ind.normalized_unit}).",
            )
            conc_rows = [
                {
                    "Category": f"Measured ({inp.contaminant_name})",
                    "Concentration": float(ind.normalized_concentration),
                    "Type": "Measured Case",
                }
            ]
            if ind.reference_guideline_value is not None and ind.reference_guideline_unit == ind.normalized_unit:
                conc_rows.append(
                    {
                        "Category": "Published Medium Benchmark",
                        "Concentration": float(ind.reference_guideline_value),
                        "Type": "Reference Benchmark",
                    }
                )
            fig_conc = px.bar(
                pd.DataFrame(conc_rows),
                x="Category",
                y="Concentration",
                color="Type",
                text_auto=".4g",
                color_discrete_map={
                    "Measured Case": PRIMARY_DARK_BLUE,
                    "Reference Benchmark": ACCENT_TEAL,
                },
                title=f"{inp.contaminant_name} in {inp.affected_medium} ({ind.normalized_unit})",
            )
            fig_conc.update_layout(
                height=300,
                margin=dict(t=42, b=16, l=12, r=12),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                yaxis=dict(title=f"Concentration ({ind.normalized_unit})", gridcolor="#E2E8F0"),
                xaxis=dict(title=""),
                legend=dict(title="", orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5),
            )
            fig_conc.update_traces(textposition="outside")
            st.plotly_chart(fig_conc, width="stretch")
            if ind.reference_guideline_value is None:
                st.caption(
                    f"No medium-specific reference benchmark configured for {inp.contaminant_name} in {inp.affected_medium}."
                )

    # B. Risk Indicator Visualization (HQ / HI and Cancer Risk vs Reference Criteria)
    has_hq = ind.screening_hazard_quotient is not None
    has_cr = ind.lifetime_cancer_risk is not None
    with st.container(border=True):
        render_section_title(
            "C. Risk Indicator Visualization Against Reference Criteria",
            "Only scientifically calculated indicators are plotted; unavailable indicators are never plotted as zero.",
        )
        if not has_hq and not has_cr:
            st.info(
                "No quantitative Hazard Quotient (HQ), Hazard Index (HI), or Lifetime Cancer Risk could be "
                "plotted because route-specific toxicity reference values (RfD, RfC, CSF, or IUR) are unavailable."
            )
        else:
            rcols = st.columns(2 if (has_hq and has_cr) else 1)
            col_idx = 0
            if has_hq:
                with rcols[col_idx]:
                    hq_rows = [
                        {
                            "Indicator": "Hazard Quotient (HQ)",
                            "Ratio": float(ind.screening_hazard_quotient),
                            "Series": "Current Case HQ",
                        }
                    ]
                    if hi_value is not None:
                        hq_rows.append(
                            {
                                "Indicator": "Compatible-Endpoint HI",
                                "Ratio": float(hi_value),
                                "Series": "Cumulative HI",
                            }
                        )
                    fig_hq = px.bar(
                        pd.DataFrame(hq_rows),
                        x="Indicator",
                        y="Ratio",
                        color="Series",
                        text_auto=".4f",
                        color_discrete_map={
                            "Current Case HQ": ACCENT_TEAL,
                            "Cumulative HI": PRIMARY_DARK_BLUE,
                        },
                        title="Non-Cancer Hazard Ratio vs. Reference Criterion (HQ = 1.0)",
                    )
                    fig_hq.add_hline(
                        y=1.0,
                        line_dash="dash",
                        line_color="#DC2626",
                        annotation_text="Reference Threshold (HQ = 1.0)",
                    )
                    fig_hq.update_layout(
                        height=300,
                        margin=dict(t=42, b=16, l=12, r=12),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        yaxis=dict(title="Dimensionless Ratio (Exposure / RfD or RfC)", gridcolor="#E2E8F0"),
                        xaxis=dict(title=""),
                        legend=dict(title="", orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5),
                    )
                    fig_hq.update_traces(textposition="outside")
                    st.plotly_chart(fig_hq, width="stretch")
                col_idx += 1

            if has_cr:
                with rcols[col_idx]:
                    cr_val = float(ind.lifetime_cancer_risk)
                    fig_cr = go.Figure()
                    fig_cr.add_trace(
                        go.Bar(
                            x=["Estimated Cancer Risk (ILCR)"],
                            y=[cr_val],
                            name="Calculated ILCR",
                            marker_color="#B45309" if cr_val <= 1e-4 else "#DC2626",
                            text=[f"{cr_val:.2e}"],
                            textposition="outside",
                        )
                    )
                    fig_cr.add_hline(
                        y=1e-6,
                        line_dash="dot",
                        line_color="#16A34A",
                        annotation_text="US EPA Lower Target (1.0E-6)",
                    )
                    fig_cr.add_hline(
                        y=1e-4,
                        line_dash="dash",
                        line_color="#DC2626",
                        annotation_text="US EPA Upper Target (1.0E-4)",
                    )
                    fig_cr.update_layout(
                        title="Incremental Lifetime Cancer Risk vs. US EPA Target Range",
                        height=300,
                        margin=dict(t=42, b=16, l=12, r=12),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        yaxis=dict(
                            title="Lifetime Cancer Probability (Log Scale)",
                            type="log",
                            gridcolor="#E2E8F0",
                        ),
                        xaxis=dict(title=""),
                        showlegend=True,
                        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5),
                    )
                    st.plotly_chart(fig_cr, width="stretch")

    # D. Scientifically Compatible Assessment Comparison
    with st.container(border=True):
        render_section_title(
            "D. Compatible Assessment Comparison",
            "Compare this assessment against stored assessments using scientifically compatible units and metrics.",
        )
        other_results = [r for r in all_results if r.assessment_id != res.assessment_id]
        if not other_results:
            st.caption("Save at least one additional assessment to enable side-by-side comparison.")
            return

        other_ids = [r.assessment_id for r in other_results]
        compare_key = f"results_compare_{res.assessment_id}"
        if compare_key in st.session_state:
            st.session_state[compare_key] = [aid for aid in st.session_state[compare_key] if aid in other_ids]
        selected_ids = st.multiselect(
            "Select stored assessments to compare with this case",
            options=other_ids,
            default=[other_ids[0]],
            format_func=lambda aid: format_assessment_option(next(r for r in other_results if r.assessment_id == aid)),
            key=compare_key,
        )
        if not selected_ids:
            st.caption("Select one or more stored assessments above to compare.")
            return

        compare_cases = [res] + [r for r in other_results if r.assessment_id in selected_ids]

        # Tabular overview of selected cases
        comp_rows = []
        incompatible_notes = []
        for r in compare_cases:
            comp_rows.append(
                {
                    "Assessment ID": r.assessment_id,
                    "Contaminant": r.inputs.contaminant_name,
                    "Concentration": f"{r.inputs.concentration:g} {r.inputs.concentration_unit}",
                    "Normalized": f"{r.indicators.normalized_concentration:g} {r.indicators.normalized_unit}",
                    "Exposure Pathway": r.inputs.exposure_pathway,
                    "Duration": f"{r.inputs.exposure_duration:g} {r.inputs.duration_unit}",
                    "Affected Medium": r.inputs.affected_medium,
                    "HQ": f"{r.indicators.screening_hazard_quotient:.4f}"
                    if r.indicators.screening_hazard_quotient is not None
                    else "Unavailable",
                    "Cancer Risk": f"{r.indicators.lifetime_cancer_risk:.2e}"
                    if r.indicators.lifetime_cancer_risk is not None
                    else "Unavailable",
                    "Status": r.risk_label,
                }
            )
            if r.indicators.normalized_unit != ind.normalized_unit:
                incompatible_notes.append(
                    f"{r.assessment_id} ({r.inputs.contaminant_name}, {r.inputs.affected_medium}, "
                    f"{r.indicators.normalized_unit}) uses a different physical unit phase than "
                    f"{res.assessment_id} ({ind.normalized_unit}) and is excluded from concentration plotting."
                )

        st.dataframe(pd.DataFrame(comp_rows), width="stretch", hide_index=True)

        if incompatible_notes:
            st.warning("**Incompatible Unit Guard:** " + " ".join(incompatible_notes))

        # Chart 1: Normalized concentration comparison ONLY for same normalized_unit
        same_unit_cases = [r for r in compare_cases if r.indicators.normalized_unit == ind.normalized_unit]
        # Chart 2: Dimensionless HQ comparison ONLY for cases with calculated HQ
        hq_cases = [r for r in compare_cases if r.indicators.screening_hazard_quotient is not None]

        cc1, cc2 = st.columns(2)
        with cc1:
            if len(same_unit_cases) >= 2:
                fig_cc = px.bar(
                    pd.DataFrame(
                        [
                            {
                                "Case": f"{r.inputs.contaminant_name} ({r.assessment_id[-6:]})",
                                "Concentration": r.indicators.normalized_concentration,
                                "Medium": r.inputs.affected_medium,
                            }
                            for r in same_unit_cases
                        ]
                    ),
                    x="Case",
                    y="Concentration",
                    color="Medium",
                    text_auto=".4g",
                    title=f"Compatible Concentration Comparison ({ind.normalized_unit})",
                )
                fig_cc.update_layout(
                    height=280,
                    margin=dict(t=40, b=14, l=10, r=10),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    yaxis=dict(title=f"Normalized Concentration ({ind.normalized_unit})", gridcolor="#E2E8F0"),
                    xaxis=dict(title=""),
                )
                st.plotly_chart(fig_cc, width="stretch")
            else:
                st.caption(
                    f"No selected comparison cases share the '{ind.normalized_unit}' concentration unit with {res.assessment_id}."
                )

        with cc2:
            if len(hq_cases) >= 2:
                fig_chq = px.bar(
                    pd.DataFrame(
                        [
                            {
                                "Case": f"{r.inputs.contaminant_name} ({r.assessment_id[-6:]})",
                                "Hazard Quotient": r.indicators.screening_hazard_quotient,
                                "Endpoint": r.indicators.target_endpoint or "Unspecified",
                            }
                            for r in hq_cases
                        ]
                    ),
                    x="Case",
                    y="Hazard Quotient",
                    color="Endpoint",
                    text_auto=".3f",
                    title="Hazard Quotient (HQ) Comparison (Dimensionless)",
                )
                fig_chq.add_hline(y=1.0, line_dash="dash", line_color="#DC2626", annotation_text="HQ = 1.0")
                fig_chq.update_layout(
                    height=280,
                    margin=dict(t=40, b=14, l=10, r=10),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    yaxis=dict(title="Hazard Quotient (Dimensionless)", gridcolor="#E2E8F0"),
                    xaxis=dict(title=""),
                )
                st.plotly_chart(fig_chq, width="stretch")
            else:
                st.caption("Fewer than two selected cases have a calculated quantitative Hazard Quotient (HQ) to plot.")


def _render_plain_language_explanation(
    res: AssessmentResult,
    ref_mgr: ReferenceDataManager,
) -> None:
    """Render 'Understanding Your Assessment' in accessible, non-specialist language."""
    inp = res.inputs
    ind = res.indicators
    ref_entry = ref_mgr.lookup_raw(inp.contaminant_name)
    chem_class = ref_entry.get("chemical_class", "environmental substance") if ref_entry else "environmental substance"
    chem_note = ref_entry.get("notes", "") if ref_entry else (
        f"'{inp.contaminant_name}' is not currently listed with validated parameters in the local toxicity database."
    )

    pathway_plain = get_pathway_explanation(inp.exposure_pathway) or (
        f"Contact occurring via {inp.exposure_pathway.lower()}."
    )
    medium_plain_map = {
        "Groundwater": "Groundwater supplies wells and aquifers; contaminants here can persist underground and reach drinking taps without visible signs.",
        "Surface water": "Surface water (rivers, lakes, reservoirs) can carry dissolved or suspended contaminants that affect drinking supplies and recreation.",
        "Soil": "Surface soil can expose people—especially children—through accidental hand-to-mouth ingestion or skin contact.",
        "Air": "Airborne gases or fine particles enter the lungs directly during breathing, so air concentration and breathing duration govern exposure.",
        "Food": "Contaminants in food items enter the body through regular meals and can accumulate depending on diet and chemical form.",
    }
    medium_plain = medium_plain_map.get(
        inp.affected_medium,
        f"'{inp.affected_medium}' is the recorded environmental compartment holding the contaminant; medium-specific properties control how easily it reaches people.",
    )

    with st.container(border=True):
        render_section_title(
            "Understanding Your Assessment",
            "Plain-language guide to what your inputs, calculated numbers, and screening status mean.",
        )
        u1, u2 = st.columns(2)
        with u1:
            st.markdown(f"**1. What is {inp.contaminant_name}?**")
            st.write(f"Classified as: *{chem_class}*. {chem_note}")

            st.markdown(f"**2. What does '{inp.exposure_pathway}' represent?**")
            st.write(pathway_plain)

            st.markdown(f"**3. Why does '{inp.affected_medium}' matter?**")
            st.write(medium_plain)

        with u2:
            st.markdown("**4. What do the calculated indicators represent?**")
            ind_notes = []
            if ind.estimated_daily_intake is not None:
                ind_notes.append(
                    f"- **ADD / CDI ({ind.estimated_daily_intake:.4g} {ind.estimated_daily_intake_unit})**: "
                    "Estimated daily amount entering the body per kilogram of body weight during the exposure window."
                )
            if ind.ladd is not None:
                ind_notes.append(
                    f"- **LADD ({ind.ladd:.4g} {ind.ladd_unit})**: "
                    "Daily intake averaged across a 70-year lifetime, used to evaluate long-term cancer-risk benchmarks."
                )
            if ind.screening_hazard_quotient is not None:
                ind_notes.append(
                    f"- **Hazard Quotient ({ind.screening_hazard_quotient:.3f})**: "
                    "Ratio comparing estimated exposure to a non-cancer reference level (values ≤ 1 do not exceed the reference dose; values > 1 warrant closer review)."
                )
            if ind.lifetime_cancer_risk is not None:
                ind_notes.append(
                    f"- **Lifetime Cancer Risk ({ind.lifetime_cancer_risk:.2e})**: "
                    "Theoretical upper-bound incremental lifetime cancer probability screened against US EPA's 1E-6 to 1E-4 management range."
                )
            if not ind_notes:
                ind_notes.append(
                    "- Quantitative dose-response indicators (HQ / Cancer Risk) were not computed because validated route-specific toxicity reference values are missing."
                )
            st.markdown("\n".join(ind_notes))

            st.markdown("**5. What the screening result indicates & next steps**")
            means, does_not_mean = _status_meaning_notes(res)
            st.write(f"{means} {does_not_mean}")


def render_assessment_results_view(
    storage: AssessmentStorage,
    ref_mgr: ReferenceDataManager,
    on_navigate: Callable[[str], None],
) -> None:
    """Render the complete 8-section Assessment Results experience."""
    render_page_header(
        "Assessment Results & Report",
        "Scientific screening summary, calculated indicators, exposure analysis, interactive visualizations, and downloadable reports.",
    )

    results = storage.load_all()
    if storage.last_warning:
        st.warning(storage.last_warning)
    if "flash_success" in st.session_state:
        st.success(st.session_state.pop("flash_success"))
    if not results:
        st.info("No assessment reports found. Run a new risk assessment to generate a report.")
        if st.button("Go to New Risk Assessment", type="primary"):
            on_navigate("New Risk Assessment")
        return

    ids = [r.assessment_id for r in results]
    selected_id = st.session_state.get("selected_assessment_id")
    if selected_id not in ids:
        selected_id = ids[0]
        st.session_state["selected_assessment_id"] = selected_id

    sel_col, nav_col1, nav_col2 = st.columns([3.0, 1.1, 1.1])
    with sel_col:
        chosen_id = st.selectbox(
            "Selected Assessment Record",
            options=ids,
            index=ids.index(selected_id),
            format_func=lambda aid: format_assessment_option(next(r for r in results if r.assessment_id == aid)),
        )
    with nav_col1:
        st.write("")
        st.write("")
        if st.button("+ New Assessment", width="stretch"):
            on_navigate("New Risk Assessment")
    with nav_col2:
        st.write("")
        st.write("")
        if st.button("View History", width="stretch"):
            on_navigate("Assessment History")

    st.session_state["selected_assessment_id"] = chosen_id
    res = next(r for r in results if r.assessment_id == chosen_id)
    inp = res.inputs
    ind = res.indicators

    if inp.is_sample_demo:
        st.info(
            "**Illustrative Demonstration Case:** This sample record is included for academic demonstration "
            "and does not represent a verified real-world contamination incident."
        )

    # Export toolbar (bound strictly to selected assessment ID with error handling)
    exp_col1, exp_col2, _ = st.columns([1.4, 1.4, 2.2])
    with exp_col1:
        try:
            pdf_bytes = get_cached_pdf_bytes(
                res,
                all_history_results=results,
            )
        except Exception as exc:  # pragma: no cover - defensive UI guard
            st.error(f"Unable to generate PDF report for {res.assessment_id}: {exc}")
        else:
            st.download_button(
                label="Download PDF Report",
                data=pdf_bytes,
                file_name=f"{res.assessment_id}_report.pdf",
                mime="application/pdf",
                key=f"dl_pdf_{res.assessment_id}",
                on_click=save_report_file,
                args=(f"{res.assessment_id}_report.pdf", pdf_bytes),
                width="stretch",
            )
    with exp_col2:
        try:
            xlsx_bytes = get_cached_excel_bytes(
                [res],
                all_history_results=results,
            )
        except Exception as exc:  # pragma: no cover - defensive UI guard
            st.error(f"Unable to generate Excel workbook for {res.assessment_id}: {exc}")
        else:
            st.download_button(
                label="Download Excel Assessment",
                data=xlsx_bytes,
                file_name=f"{res.assessment_id}_data.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key=f"dl_xlsx_{res.assessment_id}",
                on_click=save_report_file,
                args=(f"{res.assessment_id}_data.xlsx", xlsx_bytes),
                width="stretch",
            )

    st.write("")

    # 1. Assessment Overview
    with st.container(border=True):
        render_section_title(
            "1. Assessment Overview",
            "Recorded case metadata and the five primary contamination inputs.",
        )
        o1, o2, o3, o4 = st.columns(4)
        with o1:
            st.metric("Assessment ID", res.assessment_id)
            st.caption(f"Recorded: {format_timestamp_utc(res.timestamp)}")
        with o2:
            st.metric("Contaminant", inp.contaminant_name)
            st.caption(f"Medium: {inp.affected_medium}")
        with o3:
            st.metric("Concentration", f"{inp.concentration:g} {inp.concentration_unit}")
            st.caption(f"Normalized: {ind.normalized_concentration:g} {ind.normalized_unit}")
        with o4:
            st.metric("Duration", f"{inp.exposure_duration:g} {inp.duration_unit}")
            st.caption(f"Pathway: {inp.exposure_pathway}")
        if inp.notes:
            st.caption(f"Case Notes: {inp.notes}")

    # 2. Risk Assessment Status
    with st.container(border=True):
        render_section_title("2. Risk Assessment Status")
        render_risk_banner(res.risk_level, res.risk_label)
        means, does_not_mean = _status_meaning_notes(res)
        st.markdown(f"**What this result means:** {means}")
        st.markdown(f"**What this result does not mean:** {does_not_mean}")
        if not res.has_sufficient_data and res.insufficient_data_message:
            st.warning(res.insufficient_data_message)

    # Compatible-endpoint Hazard Index calculation across stored assessments matching current endpoint
    compatible_hi_val: float | None = None
    compatible_hi_note = "Not applicable (single case or no compatible-endpoint records)."
    if ind.screening_hazard_quotient is not None and ind.target_endpoint:
        same_ep_records = [
            (
                r.assessment_id,
                r.inputs.contaminant_name,
                r.indicators.screening_hazard_quotient,
                r.indicators.target_endpoint,
            )
            for r in results
            if r.indicators.target_endpoint == ind.target_endpoint
            and r.indicators.screening_hazard_quotient is not None
        ]
        if len(same_ep_records) >= 2:
            hi_groups, _ = calculate_hazard_index(same_ep_records)
            if hi_groups:
                compatible_hi_val = hi_groups[0].hazard_index
                compatible_hi_note = hi_groups[0].interpretation
        else:
            compatible_hi_note = (
                f"Only 1 stored record targets '{ind.target_endpoint}'; add another compatible-endpoint assessment to compute cumulative HI."
            )
    elif ind.screening_hazard_quotient is None:
        compatible_hi_note = "Unavailable because this case has no calculated Hazard Quotient (HQ)."

    # 3. Calculated Indicators (individual cards; never 0 for missing)
    with st.container(border=True):
        render_section_title(
            "3. Calculated Indicators",
            "Individual cards for CDI, ADD, LADD, HQ, compatible-endpoint HI, and Lifetime Cancer Risk.",
        )
        c_row1 = st.columns(3)
        with c_row1[0]:
            if ind.estimated_daily_intake is not None and inp.exposure_pathway != "Inhalation":
                _render_indicator_card(
                    "A. Chronic Daily Intake (CDI)",
                    f"{ind.estimated_daily_intake:.4g}",
                    ind.estimated_daily_intake_unit or "mg/kg-day",
                    "Calculated",
                    "Time-weighted daily intake over the specified exposure duration.",
                    available=True,
                )
            else:
                reason = (
                    "Inhalation uses Exposure Concentration (EC) per US EPA RAGS Part F."
                    if inp.exposure_pathway == "Inhalation"
                    else "Required pathway-specific exposure factors are unavailable."
                )
                _render_indicator_card(
                    "A. Chronic Daily Intake (CDI)",
                    "Not Calculated",
                    "—",
                    "Unavailable",
                    reason,
                    available=False,
                )

        with c_row1[1]:
            if inp.exposure_pathway == "Inhalation" and ind.inhalation_ec_nc is not None:
                _render_indicator_card(
                    "B. Inhalation Exposure Conc. (EC)",
                    f"{ind.inhalation_ec_nc:.4g}",
                    ind.inhalation_ec_nc_unit or "mg/m³",
                    "Calculated",
                    "Average airborne exposure concentration used with RfC (RAGS Part F).",
                    available=True,
                )
            elif ind.estimated_daily_intake is not None:
                dose_label = "B. Dermal Absorbed Dose (DAD)" if inp.exposure_pathway == "Dermal contact" else "B. Average Daily Dose (ADD)"
                _render_indicator_card(
                    dose_label,
                    f"{ind.estimated_daily_intake:.4g}",
                    ind.estimated_daily_intake_unit or "mg/kg-day",
                    "Calculated",
                    "Pathway-specific daily dose absorbed or ingested per kg body weight.",
                    available=True,
                )
            else:
                _render_indicator_card(
                    "B. Average Daily Dose (ADD)",
                    "Not Calculated",
                    "—",
                    "Unavailable",
                    "Missing chemical-specific dermal absorption (ABSd/Kp) or intake parameters.",
                    available=False,
                )

        with c_row1[2]:
            if ind.ladd is not None:
                _render_indicator_card(
                    "C. Lifetime Avg. Daily Dose (LADD)",
                    f"{ind.ladd:.4g}",
                    ind.ladd_unit or "mg/kg-day",
                    "Calculated",
                    "Daily intake averaged over a 70-year lifetime for cancer screening.",
                    available=True,
                )
            else:
                _render_indicator_card(
                    "C. Lifetime Avg. Daily Dose (LADD)",
                    "Not Calculated",
                    "—",
                    "Unavailable",
                    "Lifetime oral/dermal dose requires valid pathway dose parameters.",
                    available=False,
                )

        c_row2 = st.columns(3)
        with c_row2[0]:
            if ind.screening_hazard_quotient is not None:
                hq_interp = (
                    "Below or equal to reference dose (≤ 1); not a guarantee of safety."
                    if ind.screening_hazard_quotient <= 1.0
                    else "Exceeds reference dose (> 1); warrants priority evaluation."
                )
                hq_accent = "#16A34A" if ind.screening_hazard_quotient <= 0.5 else ("#CA8A04" if ind.screening_hazard_quotient <= 1.0 else "#DC2626")
                _render_indicator_card(
                    "D. Hazard Quotient (HQ)",
                    f"{ind.screening_hazard_quotient:.4f}",
                    "Dimensionless ratio",
                    "Calculated",
                    hq_interp,
                    accent=hq_accent,
                    available=True,
                )
            else:
                _render_indicator_card(
                    "D. Hazard Quotient (HQ)",
                    "Not Calculated",
                    "—",
                    "Unavailable",
                    f"No established route-specific RfD/RfC exists for {inp.contaminant_name} in this pathway.",
                    available=False,
                )

        with c_row2[1]:
            if compatible_hi_val is not None:
                hi_accent = "#16A34A" if compatible_hi_val <= 1.0 else "#DC2626"
                _render_indicator_card(
                    "E. Hazard Index (HI)",
                    f"{compatible_hi_val:.4f}",
                    "Dimensionless sum",
                    "Calculated",
                    compatible_hi_note,
                    accent=hi_accent,
                    available=True,
                )
            else:
                _render_indicator_card(
                    "E. Hazard Index (HI)",
                    "Not Calculated",
                    "—",
                    "Single / Unavailable",
                    compatible_hi_note,
                    available=False,
                )

        with c_row2[2]:
            if ind.lifetime_cancer_risk is not None:
                cr_val = ind.lifetime_cancer_risk
                cr_accent = "#16A34A" if cr_val < 1e-6 else ("#CA8A04" if cr_val <= 1e-4 else "#DC2626")
                cr_interp = (
                    "Below US EPA 1E-6 target."
                    if cr_val < 1e-6
                    else ("Within US EPA 1E-6 to 1E-4 range." if cr_val <= 1e-4 else "Exceeds US EPA 1E-4 upper target.")
                )
                _render_indicator_card(
                    "F. Lifetime Cancer Risk (ILCR)",
                    f"{cr_val:.2e}",
                    "Lifetime probability",
                    "Calculated",
                    cr_interp,
                    accent=cr_accent,
                    available=True,
                )
            else:
                _render_indicator_card(
                    "F. Lifetime Cancer Risk (ILCR)",
                    "Not Calculated",
                    "—",
                    "Unavailable",
                    f"No validated Cancer Slope Factor (CSF) or IUR is established for {inp.contaminant_name} via {inp.exposure_pathway}.",
                    available=False,
                )

    # 4. Exposure Analysis
    with st.container(border=True):
        render_section_title(
            "4. Exposure Analysis",
            "Exposure parameters used in calculations, distinguishing user-entered overrides from scientific defaults.",
        )
        exp_table = _build_exposure_analysis_rows(res)
        st.dataframe(pd.DataFrame(exp_table), width="stretch", hide_index=True)

    # 5. Visualizations
    render_section_title("5. Scientific Visualizations")
    _render_visualizations(res, results, compatible_hi_val)

    # 6. Calculation Details
    with st.expander("View Calculation Details", expanded=False):
        st.markdown("**Mathematical Formulas & Substituted Values**")
        formula_rows = []
        if ind.formula_noncancer:
            formula_rows.append(
                {
                    "Step": "Exposure (Non-Cancer)",
                    "Equation": ind.formula_noncancer,
                    "Substituted Values & Result": ind.substituted_noncancer,
                    "Reference / Basis": "US EPA RAGS Part A / E / F",
                }
            )
        if ind.formula_cancer:
            formula_rows.append(
                {
                    "Step": "Lifetime Exposure",
                    "Equation": ind.formula_cancer,
                    "Substituted Values & Result": ind.substituted_cancer,
                    "Reference / Basis": "US EPA RAGS (70-year lifetime)",
                }
            )
        if ind.hq_formula:
            formula_rows.append(
                {
                    "Step": "Hazard Quotient (HQ)",
                    "Equation": ind.hq_formula,
                    "Substituted Values & Result": ind.hq_substituted,
                    "Reference / Basis": ind.reference_dose_source or "Reference Library",
                }
            )
        if ind.cr_formula:
            formula_rows.append(
                {
                    "Step": "Lifetime Cancer Risk",
                    "Equation": ind.cr_formula,
                    "Substituted Values & Result": ind.cr_substituted,
                    "Reference / Basis": ind.cancer_slope_source or "Reference Library",
                }
            )
        if ind.guideline_ratio is not None and ind.reference_guideline_value is not None:
            formula_rows.append(
                {
                    "Step": "Medium Benchmark Ratio",
                    "Equation": "Ratio = C_normalized / Medium_Benchmark",
                    "Substituted Values & Result": (
                        f"{ind.normalized_concentration:g} {ind.normalized_unit} / "
                        f"{ind.reference_guideline_value:g} {ind.reference_guideline_unit} = {ind.guideline_ratio:.4f}×"
                    ),
                    "Reference / Basis": ind.reference_guideline_source or "Reference Library",
                }
            )

        if formula_rows:
            st.dataframe(pd.DataFrame(formula_rows), width="stretch", hide_index=True)

        if ind.missing_parameters:
            st.warning("**Missing Parameters Preventing Quantitative Calculation:** " + "; ".join(ind.missing_parameters))

        st.markdown("**Full Scientific Rationale**")
        st.write(res.explanation)
        if res.methodology_notes:
            st.markdown("**Methodology Notes:**")
            for note in res.methodology_notes:
                st.markdown(f"- {note}")

    # 7. Scientific Explanation ("Understanding Your Assessment")
    _render_plain_language_explanation(res, ref_mgr)

    # 8. Recommendations
    rec_col1, rec_col2 = st.columns(2)
    with rec_col1:
        with st.container(border=True):
            render_section_title("8A. Suggested Precautionary Actions")
            for item in res.precautionary_actions:
                st.markdown(f"- {item}")
    with rec_col2:
        with st.container(border=True):
            render_section_title("8B. Recommendations for Further Investigation")
            for item in res.further_investigation:
                st.markdown(f"- {item}")
    st.caption(
        "Advisory Note: Recommendations support preliminary environmental screening and academic demonstration; "
        "they do not diagnose health conditions or establish legal regulatory compliance."
    )
