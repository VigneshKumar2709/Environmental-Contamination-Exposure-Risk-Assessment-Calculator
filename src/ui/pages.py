"""Page implementations for all five application modules."""

from __future__ import annotations

from datetime import date
import math
from typing import Callable

import pandas as pd
import plotly.express as px
import streamlit as st

from risk_engine.exposure_calculations import (
    RECEPTOR_ADULT,
    RECEPTOR_CHILD,
    RECEPTOR_CUSTOM,
    default_assumptions_for_pathway,
)
from risk_engine.risk_calculations import calculate_hazard_index
from src.calculator import run_assessment
from src.models import (
    AFFECTED_MEDIA,
    CONCENTRATION_UNITS,
    CONTAMINANT_EXAMPLES,
    DURATION_UNITS,
    EXPOSURE_PATHWAYS,
    INSUFFICIENT_DATA_MESSAGE,
    RISK_LEVEL_HIGH,
    RISK_LEVEL_INSUFFICIENT,
    RISK_LEVEL_INVESTIGATION,
    RISK_LEVEL_LOW,
    RISK_LEVEL_MODERATE,
    map_medium_category,
)
from src.reference_data import ReferenceDataManager
from src.reporting import (
    get_cached_excel_bytes,
    results_to_summary_dataframe,
    save_report_file,
)
from src.storage import AssessmentStorage, get_sample_demo_input
from src.ui.results_view import render_assessment_results_view
from src.ui.styles import (
    ACCENT_TEAL,
    PRIMARY_DARK_BLUE,
    format_assessment_option,
    format_timestamp_utc,
    render_kpi_card,
    render_page_header,
    render_section_title,
)
from src.validation import get_pathway_explanation, validate_contaminant_name, validate_raw_form_inputs


# ---------------------------------------------------------------------------
# 1. DASHBOARD
# ---------------------------------------------------------------------------
def render_dashboard(
    storage: AssessmentStorage,
    on_navigate: Callable[[str], None],
) -> None:
    render_page_header(
        "Environmental Contamination Exposure & Risk Assessment Calculator",
        "Centralized monitoring dashboard for documented contamination cases, preliminary risk distribution, and recent assessment activity.",
    )

    results = storage.load_all()
    if storage.last_warning:
        st.warning(storage.last_warning)
    total = len(results)
    low_count = sum(1 for r in results if r.risk_level == RISK_LEVEL_LOW)
    mod_count = sum(1 for r in results if r.risk_level == RISK_LEVEL_MODERATE)
    high_count = sum(1 for r in results if r.risk_level == RISK_LEVEL_HIGH)
    insuff_count = sum(1 for r in results if r.risk_level == RISK_LEVEL_INSUFFICIENT)
    inv_count = sum(1 for r in results if r.risk_level == RISK_LEVEL_INVESTIGATION)

    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        render_kpi_card(
            "Total Assessments",
            total,
            PRIMARY_DARK_BLUE,
            subtitle="Stored local cases",
        )
    with col2:
        render_kpi_card(
            "Low Concern",
            low_count,
            "#15803D",
            subtitle="Low screening",
        )
    with col3:
        render_kpi_card(
            "Moderate Concern",
            mod_count,
            "#B45309",
            subtitle="Review advised",
        )
    with col4:
        render_kpi_card(
            "High Concern",
            high_count,
            "#B91C1C",
            subtitle="Priority evaluation",
        )
    with col5:
        render_kpi_card(
            "Insufficient Data",
            insuff_count,
            "#475569",
            subtitle="Missing ref values",
        )

    if inv_count > 0:
        st.caption(f"Additional status: {inv_count} assessment(s) classified as Further Investigation Required.")

    st.write("")
    act_col1, act_col2, act_col3, act_col4 = st.columns([1.2, 1.35, 1.2, 1.2])
    with act_col1:
        if st.button("+ New Risk Assessment", type="primary", width="stretch"):
            on_navigate("New Risk Assessment")
    with act_col2:
        if st.button("Load Sample Demo in Form", width="stretch"):
            _apply_sample_demo_to_form()
            on_navigate("New Risk Assessment")
    with act_col3:
        if results and st.button("Open Latest Report", width="stretch"):
            st.session_state["selected_assessment_id"] = results[0].assessment_id
            on_navigate("Assessment Results")
    with act_col4:
        if results and st.button("History & Comparison", width="stretch"):
            on_navigate("Assessment History")

    if not results:
        with st.container(border=True):
            render_section_title(
                "Getting Started — Live Demonstration & Workflow",
                "No stored assessments found yet. All dashboard metrics reflect actual saved records.",
            )
            st.markdown(
                """
                1. Click **Load Sample Demo in Form** (or **+ New Risk Assessment**) to evaluate a documented contamination case.
                2. Review validation, pathway-specific exposure indicators, and risk screening status on **Assessment Results**.
                3. Download **ReportLab PDF** or **5-Sheet Excel (.xlsx)** reports and compare cases in **Assessment History**.
                """
            )
        return

    # Environmental Indicators derived strictly from actual stored records
    quant_hqs = [r.indicators.screening_hazard_quotient for r in results if r.indicators.screening_hazard_quotient is not None]
    quant_crs = [r.indicators.lifetime_cancer_risk for r in results if r.indicators.lifetime_cancer_risk is not None]
    demo_count = sum(1 for r in results if r.inputs.is_sample_demo)
    top_medium = pd.Series([r.inputs.affected_medium for r in results]).mode().iloc[0]
    top_pathway = pd.Series([r.inputs.exposure_pathway for r in results]).mode().iloc[0]

    with st.container(border=True):
        render_section_title(
            "Key Environmental Indicators (From Stored Records)",
            "Aggregated strictly from persisted local assessments; missing quantitative metrics are excluded.",
        )
        e1, e2, e3, e4 = st.columns(4)
        with e1:
            st.metric("Primary Medium", top_medium)
        with e2:
            st.metric("Primary Pathway", top_pathway)
        with e3:
            st.metric(
                "Peak Screening HQ",
                f"{max(quant_hqs):.3f}" if quant_hqs else "Not Calculated",
            )
        with e4:
            st.metric(
                "Peak Cancer Risk",
                f"{max(quant_crs):.2e}" if quant_crs else "Not Calculated",
            )
        if demo_count > 0:
            st.caption(
                f"Record Transparency: {demo_count} of {total} stored record(s) are explicitly tagged as Illustrative Demonstration Cases."
            )

    df = results_to_summary_dataframe(results)
    st.write("")
    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:
        with st.container(border=True):
            render_section_title(
                "Risk Classification Distribution",
                "Proportion of saved assessments by preliminary screening outcome.",
            )
            risk_counts = (
                df["Risk Level"]
                .value_counts()
                .reindex(
                    [
                        RISK_LEVEL_LOW,
                        RISK_LEVEL_MODERATE,
                        RISK_LEVEL_HIGH,
                        RISK_LEVEL_INVESTIGATION,
                        RISK_LEVEL_INSUFFICIENT,
                    ],
                    fill_value=0,
                )
                .reset_index()
            )
            risk_counts.columns = ["Risk Level", "Count"]
            risk_counts = risk_counts[risk_counts["Count"] > 0]
            fig_risk = px.pie(
                risk_counts,
                names="Risk Level",
                values="Count",
                hole=0.55,
                color="Risk Level",
                color_discrete_map={
                    RISK_LEVEL_LOW: "#16A34A",
                    RISK_LEVEL_MODERATE: "#EAB308",
                    RISK_LEVEL_HIGH: "#DC2626",
                    RISK_LEVEL_INVESTIGATION: "#0284C7",
                    RISK_LEVEL_INSUFFICIENT: "#64748B",
                },
            )
            fig_risk.update_layout(
                margin=dict(t=8, b=16, l=8, r=8),
                height=265,
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                legend=dict(orientation="h", yanchor="bottom", y=-0.18, xanchor="center", x=0.5),
            )
            st.plotly_chart(fig_risk, width="stretch")

    with chart_col2:
        with st.container(border=True):
            render_section_title(
                "Assessments by Affected Medium",
                "Distribution of documented contamination cases across environmental media.",
            )
            medium_counts = df["Affected Medium"].value_counts().reset_index()
            medium_counts.columns = ["Affected Medium", "Assessments"]
            fig_med = px.bar(
                medium_counts,
                x="Affected Medium",
                y="Assessments",
                color_discrete_sequence=[ACCENT_TEAL],
                text="Assessments",
            )
            fig_med.update_layout(
                margin=dict(t=12, b=12, l=8, r=8),
                height=265,
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                yaxis=dict(dtick=1, gridcolor="#E2E8F0", title="Count"),
                xaxis=dict(title=""),
            )
            fig_med.update_traces(textposition="outside")
            st.plotly_chart(fig_med, width="stretch")

    with st.container(border=True):
        render_section_title(
            "Recent Assessment Activity",
            "Latest saved records from local assessment storage.",
        )
        recent_df = df[
            [
                "Assessment ID",
                "Timestamp (UTC)",
                "Contaminant",
                "Concentration",
                "Unit",
                "Exposure Pathway",
                "Affected Medium",
                "Risk Level",
                "Sample Demo",
            ]
        ].head(8).copy()
        recent_df["Timestamp (UTC)"] = recent_df["Timestamp (UTC)"].map(format_timestamp_utc)
        st.dataframe(recent_df, width="stretch", hide_index=True)

        sel_col, btn_col = st.columns([3.2, 1.3])
        with sel_col:
            quick_id = st.selectbox(
                "Inspect a recent report",
                options=[r.assessment_id for r in results[:8]],
                format_func=lambda aid: format_assessment_option(next(r for r in results if r.assessment_id == aid)),
                key="dashboard_quick_select",
            )
        with btn_col:
            st.write("")
            st.write("")
            if st.button("Open Selected Report", key="dashboard_open_btn", width="stretch"):
                st.session_state["selected_assessment_id"] = quick_id
                on_navigate("Assessment Results")


# ---------------------------------------------------------------------------
# 2. NEW RISK ASSESSMENT
# ---------------------------------------------------------------------------
def _apply_sample_demo_to_form() -> None:
    sample = get_sample_demo_input()
    st.session_state["form_contaminant_preset"] = "Lead"
    st.session_state["form_contaminant_name"] = sample.contaminant_name
    st.session_state["form_concentration"] = f"{sample.concentration:g}"
    st.session_state["form_conc_unit"] = sample.concentration_unit
    st.session_state["form_pathway"] = sample.exposure_pathway
    st.session_state["form_duration"] = f"{sample.exposure_duration:g}"
    st.session_state["form_duration_unit"] = sample.duration_unit
    st.session_state["form_medium"] = sample.affected_medium
    st.session_state["form_custom_medium"] = ""
    st.session_state["form_notes"] = sample.notes
    st.session_state["form_is_sample_demo"] = True
    st.session_state["form_field_errors"] = {}


def _clear_assessment_form() -> None:
    st.session_state["form_contaminant_preset"] = "Enter manually..."
    st.session_state["form_contaminant_name"] = ""
    st.session_state["form_concentration"] = ""
    st.session_state["form_conc_unit"] = "mg/L"
    st.session_state["form_pathway"] = EXPOSURE_PATHWAYS[0]
    st.session_state["form_duration"] = "1"
    st.session_state["form_duration_unit"] = "years"
    st.session_state["form_medium"] = "Groundwater"
    st.session_state["form_custom_medium"] = ""
    st.session_state["form_notes"] = ""
    st.session_state["form_is_sample_demo"] = False
    st.session_state["form_field_errors"] = {}


def _on_preset_change() -> None:
    preset = st.session_state.get("form_contaminant_preset", "Enter manually...")
    if preset != "Enter manually...":
        st.session_state["form_contaminant_name"] = preset
    else:
        st.session_state["form_contaminant_name"] = ""
    st.session_state["form_is_sample_demo"] = False


def _on_contaminant_text_change() -> None:
    typed = st.session_state.get("form_contaminant_name", "").strip()
    matched = next((ex for ex in CONTAMINANT_EXAMPLES if ex.lower() == typed.lower()), None)
    st.session_state["form_contaminant_preset"] = matched if matched else "Enter manually..."
    st.session_state["form_is_sample_demo"] = False


def render_new_assessment(
    storage: AssessmentStorage,
    ref_mgr: ReferenceDataManager,
    on_navigate: Callable[[str], None],
) -> None:
    render_page_header(
        "New Risk Assessment",
        "Enter the five documented case parameters across the sections below to calculate exposure indicators and preliminary risk screening.",
    )

    if "form_contaminant_preset" not in st.session_state:
        _clear_assessment_form()

    field_errors: dict[str, str] = st.session_state.get("form_field_errors", {})

    btn_col1, btn_col2, _ = st.columns([1.8, 1.0, 2.2])
    with btn_col1:
        st.button(
            "Load Sample Demonstration Case (Lead)",
            on_click=_apply_sample_demo_to_form,
            width="stretch",
            help="Loads Lead (0.015 mg/L, Drinking contaminated water, 1 year, Groundwater) as an illustrative demo.",
        )
    with btn_col2:
        st.button("Clear Form", on_click=_clear_assessment_form, width="stretch")

    if st.session_state.get("form_is_sample_demo"):
        st.info(
            "**Illustrative Sample Case Loaded:** Lead at 0.015 mg/L via Drinking contaminated water "
            "for 1 year (Groundwater). This is an illustrative demonstration case, not a verified real-world incident."
        )

    if field_errors:
        st.error("Please correct the highlighted field validation errors below before submitting.")

    # Section A: Contaminant Information
    with st.container(border=True):
        render_section_title(
            "A. Contaminant Information",
            "Identify the chemical agent (select a suggestion or enter any contaminant manually) and its measured concentration.",
        )
        c_col1, c_col2 = st.columns(2)
        with c_col1:
            st.selectbox(
                "Common Contaminant Suggestions (Optional Quick-Fill)",
                options=["Enter manually..."] + CONTAMINANT_EXAMPLES,
                key="form_contaminant_preset",
                on_change=_on_preset_change,
                help="Choose a common example to prefill, or select 'Enter manually...' to enter any custom contaminant.",
            )
        with c_col2:
            contaminant_name = st.text_input(
                "Contaminant Name *",
                key="form_contaminant_name",
                on_change=_on_contaminant_text_change,
                placeholder="e.g., Lead, Arsenic, Mercury, Benzene, PFAS...",
                help="Required. Enter any documented contaminant name manually.",
            )
            if "contaminant_name" in field_errors:
                st.error(field_errors["contaminant_name"])

        conc_col1, conc_col2 = st.columns([2, 1])
        with conc_col1:
            concentration_raw = st.text_input(
                "Measured Concentration *",
                key="form_concentration",
                placeholder="e.g., 0.015 or 1.5e-4",
                help="Required. Positive decimal or scientific notation (must be > 0).",
            )
            if "concentration" in field_errors:
                st.error(field_errors["concentration"])
        with conc_col2:
            conc_unit = st.selectbox(
                "Measurement Unit *",
                options=CONCENTRATION_UNITS,
                key="form_conc_unit",
                help="Use mg/L or µg/L for water; mg/kg or µg/kg for soil/food; mg/m³ or µg/m³ for air.",
            )
            if "concentration_unit" in field_errors:
                st.error(field_errors["concentration_unit"])

    # Section B: Exposure Information
    with st.container(border=True):
        render_section_title(
            "B. Exposure Information",
            "Specify how human receptors come into contact with the contaminant and for how long.",
        )
        exposure_pathway = st.selectbox(
            "Exposure Pathway *",
            options=EXPOSURE_PATHWAYS,
            key="form_pathway",
            help="Primary route through which human exposure occurs.",
        )
        pathway_desc = get_pathway_explanation(exposure_pathway)
        if pathway_desc:
            st.caption(f"Pathway note: {pathway_desc}")
        if "exposure_pathway" in field_errors:
            st.error(field_errors["exposure_pathway"])

        dur_col1, dur_col2 = st.columns([2, 1])
        with dur_col1:
            exposure_duration_raw = st.text_input(
                "Exposure Duration *",
                key="form_duration",
                placeholder="e.g., 30, 6, 1.5",
                help="Required. Positive numeric value (decimals supported; must be > 0).",
            )
            if "exposure_duration" in field_errors:
                st.error(field_errors["exposure_duration"])
        with dur_col2:
            duration_unit = st.selectbox(
                "Duration Unit *",
                options=DURATION_UNITS,
                format_func=lambda u: u.capitalize(),
                key="form_duration_unit",
            )
            if "duration_unit" in field_errors:
                st.error(field_errors["duration_unit"])

    # Section C: Environmental Information
    with st.container(border=True):
        render_section_title(
            "C. Environmental Information",
            "Select the affected environmental medium and add any relevant site context.",
        )
        affected_medium = st.selectbox(
            "Affected Medium *",
            options=AFFECTED_MEDIA,
            key="form_medium",
            help="Environmental compartment in which the contaminant was measured.",
        )
        if "affected_medium" in field_errors:
            st.error(field_errors["affected_medium"])

        custom_medium_raw = ""
        if affected_medium == "Other":
            custom_medium_raw = st.text_input(
                "Specify Affected Medium *",
                key="form_custom_medium",
                placeholder="e.g., Sediment, Indoor Dust, Industrial Effluent...",
                help="Required when 'Other' is selected.",
            )
            if "custom_medium" in field_errors:
                st.error(field_errors["custom_medium"])

        notes = st.text_area(
            "Case Notes / Sampling Context (Optional)",
            key="form_notes",
            placeholder="Optional context (e.g., sampling depth, borehole ID, or laboratory method).",
            height=72,
        )

    # Advanced Exposure Parameters (pathway-relevant, defaults cited, user-editable)
    adv_overrides: dict = {}
    with st.expander("Advanced Exposure Parameters (Optional — Scientifically Cited Defaults)"):
        st.caption(
            "Only parameters relevant to the selected exposure pathway and medium are shown. "
            "Leave defaults unchanged to use cited US EPA / WHO screening values, or modify values to customize."
        )
        receptor_profile = st.selectbox(
            "Receptor Profile",
            options=[RECEPTOR_ADULT, RECEPTOR_CHILD, RECEPTOR_CUSTOM],
            key="adv_receptor_profile",
        )
        eff_profile = RECEPTOR_ADULT if receptor_profile == RECEPTOR_CUSTOM else receptor_profile
        preview_entry = ref_mgr.lookup_raw(contaminant_name) if contaminant_name.strip() else None
        med_cat_preview = map_medium_category(affected_medium)
        preview_tox = (
            ref_mgr.get_route_toxicity_references(preview_entry, exposure_pathway, med_cat_preview)
            if preview_entry
            else {}
        )
        defaults = default_assumptions_for_pathway(
            pathway=exposure_pathway,
            medium=affected_medium,
            duration_years=1.0,
            receptor_profile=eff_profile,
            tox_refs=preview_tox,
        )

        # Scope widget keys by (profile, pathway, medium) so switching profiles/pathways refreshes defaults cleanly
        adv_prefix = f"adv_{eff_profile}_{exposure_pathway}_{affected_medium}"
        a1, a2, a3 = st.columns(3)
        with a1:
            bw_val = st.number_input(
                "Body Weight (kg)",
                min_value=1.0,
                value=float(defaults.body_weight_kg),
                step=1.0,
                key=f"{adv_prefix}_bw",
                help=defaults.parameter_sources.get("body_weight_kg", ""),
            )
            adv_overrides["body_weight_kg"] = bw_val
        with a2:
            ef_val = st.number_input(
                "Exposure Frequency (days/year)",
                min_value=1.0,
                max_value=365.0,
                value=float(defaults.exposure_frequency_days_year),
                step=5.0,
                key=f"{adv_prefix}_ef",
                help=defaults.parameter_sources.get("exposure_frequency_days_year", ""),
            )
            adv_overrides["exposure_frequency_days_year"] = ef_val
        with a3:
            lt_val = st.number_input(
                "Lifetime Averaging Time (years)",
                min_value=1.0,
                max_value=120.0,
                value=float(defaults.lifetime_years),
                step=1.0,
                key=f"{adv_prefix}_lt",
                help=defaults.parameter_sources.get("lifetime_years", ""),
            )
            adv_overrides["lifetime_years"] = lt_val
        adv_overrides["receptor_profile"] = receptor_profile

        if exposure_pathway in {"Drinking contaminated water", "Ingestion", "Consumption of contaminated food"}:
            if defaults.ingestion_rate is not None:
                ir_val = st.number_input(
                    f"Intake Rate ({defaults.ingestion_rate_unit})",
                    min_value=1e-6,
                    value=float(defaults.ingestion_rate),
                    format="%.6g",
                    key=f"{adv_prefix}_ir",
                    help=defaults.parameter_sources.get("ingestion_rate", ""),
                )
                adv_overrides["ingestion_rate"] = ir_val
        elif exposure_pathway == "Inhalation":
            ic1, ic2 = st.columns(2)
            with ic1:
                et_val = st.number_input(
                    "Exposure Time (hours/day)",
                    min_value=0.1,
                    max_value=24.0,
                    value=float(defaults.exposure_time_hours_day or 24.0),
                    step=1.0,
                    key=f"{adv_prefix}_et",
                    help=defaults.parameter_sources.get("exposure_time_hours_day", ""),
                )
                adv_overrides["exposure_time_hours_day"] = et_val
            with ic2:
                ir_air_val = st.number_input(
                    "Inhalation Rate (m³/day)",
                    min_value=0.5,
                    value=float(defaults.inhalation_rate_m3_day or 20.0),
                    step=1.0,
                    key=f"{adv_prefix}_ir_air",
                    help=defaults.parameter_sources.get("inhalation_rate_m3_day", ""),
                )
                adv_overrides["inhalation_rate_m3_day"] = ir_air_val
        elif exposure_pathway == "Dermal contact":
            dc1, dc2, dc3 = st.columns(3)
            with dc1:
                sa_val = st.number_input(
                    "Exposed Skin Area SA (cm²)",
                    min_value=1.0,
                    value=float(defaults.dermal_surface_area_cm2 or 5700.0),
                    step=100.0,
                    key=f"{adv_prefix}_sa",
                    help=defaults.parameter_sources.get("dermal_surface_area_cm2", ""),
                )
                adv_overrides["dermal_surface_area_cm2"] = sa_val
            if affected_medium == "Soil":
                with dc2:
                    af_val = st.number_input(
                        "Soil Adherence AF (mg/cm²)",
                        min_value=0.001,
                        value=float(defaults.soil_adherence_mg_cm2 or 0.07),
                        format="%.4g",
                        key=f"{adv_prefix}_af",
                        help=defaults.parameter_sources.get("soil_adherence_mg_cm2", ""),
                    )
                    adv_overrides["soil_adherence_mg_cm2"] = af_val
                with dc3:
                    abs_default = defaults.dermal_abs_fraction
                    abs_val = st.number_input(
                        "Dermal Absorption ABSd (0 = unavailable)",
                        min_value=0.0,
                        max_value=1.0,
                        value=float(abs_default) if abs_default is not None else 0.0,
                        format="%.4g",
                        key=f"{adv_prefix}_abs_{contaminant_name.strip().lower()}",
                        help=defaults.parameter_sources.get(
                            "dermal_abs_fraction",
                            "No default ABSd in database; enter a documented value or leave 0 to flag insufficient data.",
                        ),
                    )
                    if abs_val > 0:
                        adv_overrides["dermal_abs_fraction"] = abs_val
            elif affected_medium in {"Groundwater", "Surface water"}:
                with dc2:
                    tev_val = st.number_input(
                        "Event Duration t_event (hr/event)",
                        min_value=0.01,
                        max_value=24.0,
                        value=float(defaults.dermal_event_hours or 0.58),
                        format="%.3g",
                        key=f"{adv_prefix}_tev",
                        help=defaults.parameter_sources.get("dermal_event_hours", ""),
                    )
                    adv_overrides["dermal_event_hours"] = tev_val
                with dc3:
                    kp_default = defaults.dermal_kp_cm_hr
                    kp_val = st.number_input(
                        "Permeability Kp (cm/hr, 0 = unavailable)",
                        min_value=0.0,
                        value=float(kp_default) if kp_default is not None else 0.0,
                        format="%.5g",
                        key=f"{adv_prefix}_kp_{contaminant_name.strip().lower()}",
                        help=defaults.parameter_sources.get(
                            "dermal_kp_cm_hr",
                            "No default Kp in database; enter a documented value or leave 0 to flag insufficient data.",
                        ),
                    )
                    if kp_val > 0:
                        adv_overrides["dermal_kp_cm_hr"] = kp_val

    st.write("")
    if st.button("Calculate Risk", type="primary", width="stretch"):
        is_demo = bool(st.session_state.get("form_is_sample_demo", False))
        sample = get_sample_demo_input()

        val_res = validate_raw_form_inputs(
            contaminant_name=contaminant_name,
            concentration_raw=concentration_raw,
            concentration_unit=conc_unit,
            exposure_pathway=exposure_pathway,
            exposure_duration_raw=exposure_duration_raw,
            duration_unit=duration_unit,
            affected_medium_choice=affected_medium,
            custom_medium_raw=custom_medium_raw,
            is_sample_demo=is_demo,
            notes=notes,
        )

        if not val_res.is_valid or val_res.cleaned_input is None:
            st.session_state["form_field_errors"] = val_res.field_errors
            st.rerun()
        else:
            cleaned = val_res.cleaned_input
            cleaned.exposure_assumptions = adv_overrides
            if is_demo and (
                cleaned.contaminant_name != sample.contaminant_name
                or cleaned.concentration != sample.concentration
                or cleaned.concentration_unit != sample.concentration_unit
                or cleaned.exposure_pathway != sample.exposure_pathway
                or cleaned.exposure_duration != sample.exposure_duration
                or cleaned.duration_unit != sample.duration_unit
                or cleaned.affected_medium != sample.affected_medium
            ):
                cleaned.is_sample_demo = False

            try:
                result = run_assessment(cleaned, reference_manager=ref_mgr)
                saved_result = storage.save(result)
            except Exception as exc:  # pragma: no cover - defensive integration guard
                st.error(f"Unable to complete or save assessment: {exc}")
            else:
                st.session_state["form_field_errors"] = {}
                st.session_state["selected_assessment_id"] = saved_result.assessment_id
                st.session_state["flash_success"] = (
                    f"Assessment {saved_result.assessment_id} validated, calculated, and saved to local history."
                )
                on_navigate("Assessment Results")

    st.write("")
    with st.expander("Configurable Scientific Reference Data (Inspect or Extend Benchmarks)"):
        st.caption(
            "When a contaminant lacks scientifically sourced benchmarks here, the engine reports: "
            f"'{INSUFFICIENT_DATA_MESSAGE}'"
        )
        all_refs = ref_mgr.list_all()
        ref_rows = []
        for entry in all_refs.values():
            mg = entry.get("media_guidelines", {})
            tox = entry.get("toxicity", {})
            ref_rows.append(
                {
                    "Contaminant": entry.get("display_name"),
                    "Class": entry.get("chemical_class"),
                    "Water (mg/L)": mg.get("water", {}).get("value"),
                    "Soil (mg/kg)": mg.get("soil", {}).get("value"),
                    "Air (mg/m³)": mg.get("air", {}).get("value"),
                    "Food (mg/kg)": mg.get("food", {}).get("value"),
                    "Oral RfD (mg/kg-day)": (tox.get("oral_rfd") or {}).get("value"),
                    "Oral CSF (mg/kg-d)^-1": (tox.get("oral_csf") or {}).get("value"),
                    "Inhalation RfC (mg/m³)": (tox.get("inhalation_rfc") or {}).get("value"),
                    "Inhalation IUR (µg/m³)^-1": (tox.get("inhalation_iur") or {}).get("value"),
                }
            )
        st.dataframe(pd.DataFrame(ref_rows), width="stretch", hide_index=True)

        st.markdown("#### Add or Update Contaminant Reference Values")
        with st.form("add_reference_form"):
            rc1, rc2 = st.columns(2)
            with rc1:
                new_name = st.text_input("Contaminant Name *", placeholder="e.g., Nitrate")
                new_water = st.number_input("Water Guideline (mg/L, 0 = none)", min_value=0.0, format="%.6g")
                new_soil = st.number_input("Soil Guideline (mg/kg, 0 = none)", min_value=0.0, format="%.6g")
                new_rfd = st.number_input("Oral RfD (mg/kg-day, 0 = none)", min_value=0.0, format="%.6g")
                new_csf = st.number_input("Oral Cancer Slope Factor (mg/kg-day)^-1 (0 = none)", min_value=0.0, format="%.6g")
                new_org = st.text_input("Reference Organization *", value="US EPA / WHO")
            with rc2:
                new_class = st.text_input("Chemical Class", value="Configured Contaminant")
                new_air = st.number_input("Air Guideline (mg/m³, 0 = none)", min_value=0.0, format="%.6g")
                new_food = st.number_input("Food Guideline (mg/kg, 0 = none)", min_value=0.0, format="%.6g")
                new_rfc = st.number_input("Inhalation RfC (mg/m³, 0 = none)", min_value=0.0, format="%.6g")
                new_iur = st.number_input("Inhalation Unit Risk (µg/m³)^-1 (0 = none)", min_value=0.0, format="%.6g")
                new_year = st.text_input("Publication / Revision Year *", value="2024")
            new_source = st.text_input("Source Document Citation *", value="US EPA IRIS / WHO Drinking-Water Guidelines")
            new_endpoint = st.text_input("Target Toxicological Endpoint", value="Systemic / Target organ toxicity")
            new_notes = st.text_input("Scientific Notes", value="User-configured toxicity benchmark.")

            save_ref = st.form_submit_button("Save Reference Benchmark")
            if save_ref:
                clean_ref_name, ref_name_err = validate_contaminant_name(new_name)
                if ref_name_err:
                    st.error(ref_name_err)
                elif all(v <= 0 for v in [new_water, new_soil, new_air, new_food, new_rfd, new_rfc, new_csf, new_iur]):
                    st.error("Provide at least one positive guideline or toxicity reference value.")
                else:
                    ref_mgr.upsert_contaminant(
                        name=clean_ref_name,
                        chemical_class=new_class,
                        notes=new_notes,
                        water_guideline=new_water if new_water > 0 else None,
                        water_source=new_source,
                        soil_guideline=new_soil if new_soil > 0 else None,
                        soil_source=new_source,
                        air_guideline=new_air if new_air > 0 else None,
                        air_source=new_source,
                        food_guideline=new_food if new_food > 0 else None,
                        food_source=new_source,
                        oral_rfd=new_rfd if new_rfd > 0 else None,
                        oral_rfd_source=new_source,
                        inhalation_rfc=new_rfc if new_rfc > 0 else None,
                        inhalation_rfc_source=new_source,
                        oral_csf=new_csf if new_csf > 0 else None,
                        oral_csf_source=new_source,
                        inhalation_iur=new_iur if new_iur > 0 else None,
                        inhalation_iur_source=new_source,
                        organization=new_org,
                        publication_year=new_year,
                        target_endpoint=new_endpoint,
                    )
                    st.success(f"Saved reference benchmark for '{new_name.strip()}'.")
                    st.rerun()

        r_act1, r_act2 = st.columns(2)
        with r_act1:
            del_target = st.selectbox(
                "Remove Reference Entry",
                options=[e.get("display_name", k) for k, e in all_refs.items()],
                key="ref_delete_select",
            )
            if st.button("Delete Selected Reference Entry"):
                if ref_mgr.delete_custom(del_target):
                    st.success(f"Removed '{del_target}' from configured reference database.")
                    st.rerun()
        with r_act2:
            st.write("")
            st.write("")
            if st.button("Reset Reference Library to Built-in Defaults"):
                ref_mgr.reset_defaults()
                st.success("Restored built-in reference benchmarks.")
                st.rerun()


# ---------------------------------------------------------------------------
# 3. ASSESSMENT RESULTS
# ---------------------------------------------------------------------------
def render_assessment_results(
    storage: AssessmentStorage,
    ref_mgr: ReferenceDataManager,
    on_navigate: Callable[[str], None],
) -> None:
    """Delegate to the structured 8-section Assessment Results view."""
    render_assessment_results_view(
        storage=storage,
        ref_mgr=ref_mgr,
        on_navigate=on_navigate,
    )


# ---------------------------------------------------------------------------
# 4. ASSESSMENT HISTORY
# ---------------------------------------------------------------------------
def _parse_record_date(timestamp_iso: str) -> date:
    try:
        return date.fromisoformat(timestamp_iso[:10])
    except ValueError:
        return date.today()


def _clear_history_filters(
    min_date: date,
    max_date: date,
    all_contaminants: list[str],
    all_pathways: list[str],
    all_media: list[str],
    all_statuses: list[str],
) -> None:
    st.session_state["hist_search"] = ""
    st.session_state["hist_date_start"] = min_date
    st.session_state["hist_date_end"] = max_date
    st.session_state["hist_contaminants"] = list(all_contaminants)
    st.session_state["hist_pathways"] = list(all_pathways)
    st.session_state["hist_media"] = list(all_media)
    st.session_state["hist_statuses"] = list(all_statuses)
    st.session_state["hist_page_num"] = 1


def render_assessment_history(
    storage: AssessmentStorage,
    on_navigate: Callable[[str], None],
) -> None:
    render_page_header(
        "Assessment History & Data Management",
        "Search, filter, inspect stored snapshots, compare scientifically compatible cases, export to Excel, or safely remove records.",
    )

    results = storage.load_all()
    if storage.last_warning:
        st.warning(storage.last_warning)
    if "flash_success" in st.session_state:
        st.success(st.session_state.pop("flash_success"))
    if not results:
        st.info("Assessment history is currently empty. Create a new assessment to populate history.")
        if st.button("Create New Assessment", type="primary"):
            on_navigate("New Risk Assessment")
        return

    all_dates = [_parse_record_date(r.timestamp) for r in results]
    min_date, max_date = min(all_dates), max(all_dates)
    all_contaminants = sorted({r.inputs.contaminant_name for r in results})
    all_pathways = sorted({r.inputs.exposure_pathway for r in results})
    all_media = sorted({r.inputs.affected_medium for r in results})
    all_statuses = [
        RISK_LEVEL_LOW,
        RISK_LEVEL_MODERATE,
        RISK_LEVEL_HIGH,
        RISK_LEVEL_INVESTIGATION,
        RISK_LEVEL_INSUFFICIENT,
    ]

    # Ensure widget defaults remain valid when new records are added or removed
    if "hist_search" not in st.session_state:
        st.session_state["hist_search"] = ""
    if "hist_date_start" not in st.session_state:
        st.session_state["hist_date_start"] = min_date
    elif st.session_state["hist_date_start"] < min_date or st.session_state["hist_date_start"] > max_date:
        st.session_state["hist_date_start"] = min_date

    if "hist_date_end" not in st.session_state:
        st.session_state["hist_date_end"] = max_date
    elif st.session_state["hist_date_end"] < min_date or st.session_state["hist_date_end"] > max_date:
        st.session_state["hist_date_end"] = max_date
    if "hist_contaminants" not in st.session_state:
        st.session_state["hist_contaminants"] = list(all_contaminants)
    else:
        st.session_state["hist_contaminants"] = [
            c for c in st.session_state["hist_contaminants"] if c in all_contaminants
        ] or list(all_contaminants)
    if "hist_pathways" not in st.session_state:
        st.session_state["hist_pathways"] = list(all_pathways)
    else:
        st.session_state["hist_pathways"] = [
            p for p in st.session_state["hist_pathways"] if p in all_pathways
        ] or list(all_pathways)
    if "hist_media" not in st.session_state:
        st.session_state["hist_media"] = list(all_media)
    else:
        st.session_state["hist_media"] = [
            m for m in st.session_state["hist_media"] if m in all_media
        ] or list(all_media)
    if "hist_statuses" not in st.session_state:
        st.session_state["hist_statuses"] = list(all_statuses)

    with st.container(border=True):
        render_section_title(
            "Search & Filter Stored Assessments",
            "All filters combine dynamically; historical records are retrieved directly without recalculation.",
        )
        s_col1, s_col2, s_col3, s_col4 = st.columns([2.2, 1.0, 1.0, 1.0])
        with s_col1:
            search_term = st.text_input(
                "Search (ID, Contaminant, Pathway, or Medium)",
                key="hist_search",
                placeholder="e.g., ERA-2026, Lead, Inhalation, Soil...",
            )
        with s_col2:
            start_d = st.date_input(
                "From Date",
                key="hist_date_start",
                min_value=min_date,
                max_value=max_date,
            )
        with s_col3:
            end_d = st.date_input(
                "To Date",
                key="hist_date_end",
                min_value=min_date,
                max_value=max_date,
            )
        with s_col4:
            st.write("")
            st.write("")
            st.button(
                "Clear Filters",
                on_click=_clear_history_filters,
                args=(min_date, max_date, all_contaminants, all_pathways, all_media, all_statuses),
                width="stretch",
            )

        f1, f2, f3, f4 = st.columns(4)
        with f1:
            contam_filter = st.multiselect("Contaminant", options=all_contaminants, key="hist_contaminants")
        with f2:
            pathway_filter = st.multiselect("Exposure Pathway", options=all_pathways, key="hist_pathways")
        with f3:
            medium_filter = st.multiselect("Affected Medium", options=all_media, key="hist_media")
        with f4:
            status_filter = st.multiselect("Assessment Status", options=all_statuses, key="hist_statuses")

        filtered = results
        if search_term.strip():
            q = search_term.strip().lower()
            filtered = [
                r
                for r in filtered
                if (
                    q in r.assessment_id.lower()
                    or q in r.inputs.contaminant_name.lower()
                    or q in r.inputs.exposure_pathway.lower()
                    or q in r.inputs.affected_medium.lower()
                )
            ]
        if start_d and end_d:
            d_lo, d_hi = (start_d, end_d) if start_d <= end_d else (end_d, start_d)
            filtered = [r for r in filtered if d_lo <= _parse_record_date(r.timestamp) <= d_hi]
        filtered = [r for r in filtered if r.inputs.contaminant_name in contam_filter]
        filtered = [r for r in filtered if r.inputs.exposure_pathway in pathway_filter]
        filtered = [r for r in filtered if r.inputs.affected_medium in medium_filter]
        filtered = [r for r in filtered if r.risk_level in status_filter]

        # Pagination + Export bar
        p_col1, p_col2, p_col3, p_col4 = st.columns([1.2, 1.2, 1.4, 1.4])
        with p_col1:
            page_size = st.selectbox("Rows per page", options=[10, 25, 50], index=0, key="hist_page_size")
        total_filtered = len(filtered)
        total_pages = max(1, math.ceil(total_filtered / page_size))
        with p_col2:
            page_num = int(
                st.number_input(
                    f"Page (1–{total_pages})",
                    min_value=1,
                    max_value=total_pages,
                    value=min(int(st.session_state.get("hist_page_num", 1)), total_pages),
                    step=1,
                    key="hist_page_num",
                )
            )
        with p_col3:
            st.write("")
            st.write("")
            st.caption(f"Showing {total_filtered} of {len(results)} stored record(s)")
        with p_col4:
            st.write("")
            st.write("")
            export_target = filtered if filtered else results
            export_label = (
                "Export Filtered History (.xlsx)"
                if len(filtered) != len(results) and filtered
                else "Export Complete History (.xlsx)"
            )
            try:
                xlsx_bytes = get_cached_excel_bytes(
                    export_target,
                    all_history_results=results,
                )
            except Exception as exc:  # pragma: no cover - defensive UI guard
                st.error(f"Unable to generate Excel history export: {exc}")
            else:
                st.download_button(
                    export_label,
                    data=xlsx_bytes,
                    file_name="environmental_assessments_history.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="dl_history_xlsx",
                    on_click=save_report_file,
                    args=("environmental_assessments_history.xlsx", xlsx_bytes),
                    width="stretch",
                )

        if not filtered:
            st.warning("No assessment records match your current search or filter criteria.")
        else:
            start_idx = (page_num - 1) * page_size
            page_records = filtered[start_idx : start_idx + page_size]
            table_rows = [
                {
                    "Assessment ID": r.assessment_id,
                    "Date and Time": format_timestamp_utc(r.timestamp),
                    "Contaminant": r.inputs.contaminant_name,
                    "Concentration": f"{r.inputs.concentration:g} {r.inputs.concentration_unit}",
                    "Exposure Pathway": r.inputs.exposure_pathway,
                    "Exposure Duration": f"{r.inputs.exposure_duration:g} {r.inputs.duration_unit}",
                    "Affected Medium": r.inputs.affected_medium,
                    "Assessment Status": r.risk_label,
                    "Record Origin": "Illustrative Demo" if r.inputs.is_sample_demo else "User Record",
                }
                for r in page_records
            ]
            st.dataframe(pd.DataFrame(table_rows), width="stretch", hide_index=True)

    # Individual Assessment Details & Safe Deletion
    with st.container(border=True):
        render_section_title(
            "Inspect Stored Record or Delete Individual Assessment",
            "Inspect frozen stored snapshots without recalculating, open the full visual report, or delete a single confirmed record.",
        )
        selectable_pool = filtered if filtered else results
        act_col1, act_col2, act_col3 = st.columns([3.0, 1.2, 1.3])
        with act_col1:
            target_id = st.selectbox(
                "Select Assessment Record",
                options=[r.assessment_id for r in selectable_pool],
                format_func=lambda aid: format_assessment_option(
                    next(r for r in selectable_pool if r.assessment_id == aid)
                ),
                key="history_manage_select",
            )
        selected_rec = next(r for r in selectable_pool if r.assessment_id == target_id)

        with act_col2:
            st.write("")
            st.write("")
            if st.button("Open Full Report", type="primary", width="stretch"):
                st.session_state["selected_assessment_id"] = target_id
                on_navigate("Assessment Results")
        with act_col3:
            st.write("")
            st.write("")
            confirm_del = st.checkbox(
                f"Confirm delete {target_id}",
                key="history_confirm_delete",
            )
            if st.button("Delete Record", width="stretch", disabled=not confirm_del):
                if storage.delete(target_id):
                    if st.session_state.get("selected_assessment_id") == target_id:
                        st.session_state.pop("selected_assessment_id", None)
                    st.session_state["flash_success"] = (
                        f"Deleted assessment {target_id}. All remaining records were preserved."
                    )
                    st.rerun()

        with st.expander(f"Stored Assessment Snapshot — {selected_rec.assessment_id} (Read-Only Historical Record)"):
            s_inp = selected_rec.inputs
            s_ind = selected_rec.indicators
            snap1, snap2 = st.columns(2)
            with snap1:
                st.markdown("**Original Input Parameters**")
                st.markdown(
                    f"- **Contaminant:** {s_inp.contaminant_name}\n"
                    f"- **Concentration:** {s_inp.concentration:g} {s_inp.concentration_unit}\n"
                    f"- **Exposure Pathway:** {s_inp.exposure_pathway}\n"
                    f"- **Exposure Duration:** {s_inp.exposure_duration:g} {s_inp.duration_unit}\n"
                    f"- **Affected Medium:** {s_inp.affected_medium}\n"
                    f"- **Recorded Timestamp:** {format_timestamp_utc(selected_rec.timestamp)}"
                )
                st.markdown("**Exposure Assumptions & Reference Metadata**")
                st.caption(f"Reference DB Version: {s_ind.reference_db_version}")
                if s_ind.formula_ids:
                    st.caption(f"Formula Identifiers: {', '.join(s_ind.formula_ids)}")
                for a in s_ind.assumptions_used[:6]:
                    st.markdown(f"- {a}")
            with snap2:
                st.markdown("**Stored Calculated Indicators & Status**")
                st.markdown(
                    f"- **Status:** {selected_rec.risk_label}\n"
                    f"- **Normalized Concentration:** {s_ind.normalized_concentration:g} {s_ind.normalized_unit}\n"
                    f"- **ADD / CDI:** {f'{s_ind.estimated_daily_intake:.6g} {s_ind.estimated_daily_intake_unit}' if s_ind.estimated_daily_intake is not None else 'Not calculated'}\n"
                    f"- **LADD:** {f'{s_ind.ladd:.6g} {s_ind.ladd_unit}' if s_ind.ladd is not None else 'Not calculated'}\n"
                    f"- **Hazard Quotient (HQ):** {f'{s_ind.screening_hazard_quotient:.4f}' if s_ind.screening_hazard_quotient is not None else 'Not calculated'}\n"
                    f"- **Lifetime Cancer Risk:** {f'{s_ind.lifetime_cancer_risk:.2e}' if s_ind.lifetime_cancer_risk is not None else 'Not calculated'}\n"
                    f"- **Reference Source:** {s_ind.reference_dose_source or s_ind.reference_guideline_source or 'Unavailable'}"
                )
                st.markdown("**Stored Explanation & Recommendations**")
                st.write(selected_rec.explanation)
                for rec_item in selected_rec.precautionary_actions[:2]:
                    st.markdown(f"- {rec_item}")

    # Scientifically Compatible Case Comparison
    with st.container(border=True):
        render_section_title(
            "Compare Contamination Cases",
            "Select two or more stored assessments to compare inputs, indicators, and statuses with scientific compatibility guards.",
        )
        if len(results) < 2:
            st.caption("Save at least two assessments to compare cases side-by-side.")
        else:
            valid_ids = [r.assessment_id for r in results]
            default_compare = valid_ids[:2]
            if "hist_compare_ids" in st.session_state:
                st.session_state["hist_compare_ids"] = [
                    aid for aid in st.session_state["hist_compare_ids"] if aid in valid_ids
                ]
            compare_ids = st.multiselect(
                "Select assessments to compare",
                options=valid_ids,
                default=default_compare,
                format_func=lambda aid: format_assessment_option(next(r for r in results if r.assessment_id == aid)),
                key="hist_compare_ids",
            )
            if len(compare_ids) >= 2:
                selected_cases = [r for r in results if r.assessment_id in compare_ids]
                comp_rows = [
                    {
                        "Assessment ID": r.assessment_id,
                        "Contaminant": r.inputs.contaminant_name,
                        "Concentration": f"{r.inputs.concentration:g} {r.inputs.concentration_unit}",
                        "Exposure Pathway": r.inputs.exposure_pathway,
                        "Exposure Duration": f"{r.inputs.exposure_duration:g} {r.inputs.duration_unit}",
                        "Affected Medium": r.inputs.affected_medium,
                        "ADD / CDI": (
                            f"{r.indicators.estimated_daily_intake:.4g} {r.indicators.estimated_daily_intake_unit}"
                            if r.indicators.estimated_daily_intake is not None
                            else "Unavailable"
                        ),
                        "HQ": (
                            f"{r.indicators.screening_hazard_quotient:.4f}"
                            if r.indicators.screening_hazard_quotient is not None
                            else "Unavailable"
                        ),
                        "Cancer Risk": (
                            f"{r.indicators.lifetime_cancer_risk:.2e}"
                            if r.indicators.lifetime_cancer_risk is not None
                            else "Unavailable"
                        ),
                        "Assessment Status": r.risk_label,
                    }
                    for r in selected_cases
                ]
                st.dataframe(pd.DataFrame(comp_rows), width="stretch", hide_index=True)

                # Scientific compatibility checks
                unique_media = {r.inputs.affected_medium for r in selected_cases}
                unique_units = {r.indicators.normalized_unit for r in selected_cases}
                unique_pathways = {r.inputs.exposure_pathway for r in selected_cases}

                compat_warnings: list[str] = []
                if len(unique_units) > 1 or len(unique_media) > 1:
                    compat_warnings.append(
                        f"Selected cases span multiple media ({', '.join(sorted(unique_media))}) or normalized units "
                        f"({', '.join(sorted(unique_units))}); concentrations across different media are not directly comparable."
                    )
                if len(unique_pathways) > 1:
                    compat_warnings.append(
                        f"Selected cases use different exposure pathways ({', '.join(sorted(unique_pathways))}); "
                        "pathway-specific doses are not equivalent."
                    )
                if compat_warnings:
                    st.warning("**Scientific Comparison Limitation:** " + " ".join(compat_warnings))

                c_chart1, c_chart2 = st.columns(2)
                with c_chart1:
                    if len(unique_units) == 1 and len(unique_media) == 1:
                        norm_u = next(iter(unique_units))
                        fig_c = px.bar(
                            pd.DataFrame(
                                [
                                    {
                                        "Case": f"{r.inputs.contaminant_name} ({r.assessment_id[-6:]})",
                                        "Normalized Concentration": r.indicators.normalized_concentration,
                                    }
                                    for r in selected_cases
                                ]
                            ),
                            x="Case",
                            y="Normalized Concentration",
                            text_auto=".4g",
                            color_discrete_sequence=[PRIMARY_DARK_BLUE],
                            title=f"Compatible Concentration Comparison ({norm_u}, {next(iter(unique_media))})",
                        )
                        fig_c.update_layout(
                            height=300,
                            margin=dict(t=36, b=10, l=10, r=10),
                            paper_bgcolor="rgba(0,0,0,0)",
                            plot_bgcolor="rgba(0,0,0,0)",
                            yaxis=dict(title=f"Concentration ({norm_u})", gridcolor="#E2E8F0"),
                        )
                        st.plotly_chart(fig_c, width="stretch")
                    else:
                        st.info(
                            "Concentration bar chart omitted because selected cases use different media or measurement units."
                        )

                with c_chart2:
                    hq_cases = [r for r in selected_cases if r.indicators.screening_hazard_quotient is not None]
                    if len(hq_cases) >= 2:
                        fig_comp = px.bar(
                            pd.DataFrame(
                                [
                                    {
                                        "Case": f"{r.inputs.contaminant_name} ({r.assessment_id[-6:]})",
                                        "Hazard Quotient (HQ)": r.indicators.screening_hazard_quotient,
                                        "Endpoint": r.indicators.target_endpoint or "Unspecified",
                                    }
                                    for r in hq_cases
                                ]
                            ),
                            x="Case",
                            y="Hazard Quotient (HQ)",
                            color="Endpoint",
                            text_auto=".3f",
                            title="Dimensionless Hazard Quotient (HQ) Comparison",
                        )
                        fig_comp.add_hline(
                            y=1.0,
                            line_dash="dash",
                            line_color="#DC2626",
                            annotation_text="Reference Threshold (HQ = 1.0)",
                        )
                        fig_comp.update_layout(
                            height=300,
                            margin=dict(t=36, b=10, l=10, r=10),
                            paper_bgcolor="rgba(0,0,0,0)",
                            plot_bgcolor="rgba(0,0,0,0)",
                            yaxis=dict(title="Hazard Quotient (Dimensionless)", gridcolor="#E2E8F0"),
                        )
                        st.plotly_chart(fig_comp, width="stretch")
                    else:
                        st.info("Fewer than two selected cases have a calculated quantitative Hazard Quotient (HQ) to plot.")

                # Compatible-Endpoint Cumulative Hazard Index (HI)
                hi_groups, hi_excluded = calculate_hazard_index(
                    [
                        (
                            r.assessment_id,
                            r.inputs.contaminant_name,
                            r.indicators.screening_hazard_quotient,
                            r.indicators.target_endpoint,
                        )
                        for r in selected_cases
                    ]
                )
                st.markdown("#### Cumulative Hazard Index (HI) by Compatible Endpoint")
                if hi_groups:
                    for grp in hi_groups:
                        st.info(
                            f"**Endpoint: {grp.target_endpoint}** — {grp.interpretation} "
                            f"(Included: {', '.join(grp.included_ids)})"
                        )
                else:
                    st.caption(
                        "No two selected cases share a compatible quantitative HQ and target toxicological endpoint to sum into a Hazard Index."
                    )
                if hi_excluded:
                    with st.expander("Excluded from Hazard Index Summation (Endpoint / Data Safeguard)"):
                        for note in hi_excluded:
                            st.markdown(f"- {note}")
            else:
                st.caption("Select at least 2 assessments above to view the comparison table and chart.")


# ---------------------------------------------------------------------------
# 5. ABOUT THE PROJECT
# ---------------------------------------------------------------------------
def render_about_project() -> None:
    render_page_header(
        "About the Project",
        "Scientific background, exposure assessment workflow, methodology, and academic scope of this MVP.",
    )

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            render_section_title("Environmental Contamination & Exposure Assessment")
            st.markdown(
                """
                **Environmental contamination** occurs when chemical, physical, or biological agents
                are introduced into soil, groundwater, surface water, air, or food systems at levels above
                natural background conditions.

                **Exposure assessment** evaluates how human receptors come into contact with a contaminant—by
                linking measured concentration, environmental medium, exposure pathway, and contact duration.

                **Why risk assessment matters:** Concentration alone cannot determine health concern.
                Transparent preliminary screening prioritizes confirmatory testing and protects vulnerable populations.
                """
            )
    with c2:
        with st.container(border=True):
            render_section_title("Five Primary Input Parameters")
            st.markdown(
                """
                1. **Contaminant:** Chemical agent (e.g., Lead, Arsenic, Mercury, Benzene, or manual entry).
                2. **Concentration:** Measured level and unit (`mg/L`, `µg/L`, `mg/kg`, `µg/kg`, `mg/m³`, `µg/m³`).
                3. **Exposure Pathway:** Ingestion, drinking contaminated water, inhalation, dermal contact, or contaminated food consumption.
                4. **Exposure Duration:** Contact timeframe expressed in days, months, or years.
                5. **Affected Medium:** Soil, groundwater, surface water, air, food, or other medium.
                """
            )

    with st.container(border=True):
        render_section_title("Assessment Workflow")
        steps = [
            ("Step 1", "Input Data", "Capture the 5 case parameters and optional notes."),
            ("Step 2", "Data Validation", "Check completeness, numeric bounds, and unit-medium match."),
            ("Step 3", "Exposure Assessment", "Normalize units/duration and compute intake indicators."),
            ("Step 4", "Risk Screening", "Compare against WHO/EPA reference benchmarks transparently."),
            ("Step 5", "Assessment Report", "Generate structured findings, PDF report, and Excel export."),
        ]
        wcols = st.columns(5)
        for col, (num, name, desc) in zip(wcols, steps):
            with col:
                st.markdown(
                    f"""
                    <div class="era-workflow-box">
                        <div class="era-workflow-step">{num}</div>
                        <div class="era-workflow-name">{name}</div>
                        <div class="era-workflow-desc">{desc}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    m1, m2 = st.columns(2)
    with m1:
        with st.container(border=True):
            render_section_title("Calculation Methodology & Classification Rules")
            st.markdown(
                """
                - **Ingestion (`CDI / ADD`):** `(C × IR × EF × ED) / (BW × AT_nc)` (`mg/kg-day`); `LADD` averages over `70 years × 365 days`. Defaults: Adult `70 kg`, `2.0 L/day` water (`100 mg/day` soil, `0.2 kg/day` food); Child `15 kg`, `1.0 L/day` water (`200 mg/day` soil).
                - **Inhalation (`US EPA RAGS Part F`):** `EC_nc = (C_air × ET × EF × ED) / (ED × 365 × 24)` (`mg/m³`); `HQ = EC_nc / RfC`; `Cancer Risk = EC_lifetime (µg/m³) × IUR`.
                - **Dermal Contact (`US EPA RAGS Part E`):** Computes `DAD_soil` (requiring `SA`, `AF`, `ABSd`) or `DAD_water` (requiring `Kp`, `t_event`, `EV`, `SA`) using `GIABS`-adjusted toxicity values where available.
                - **Non-Cancer & Cancer Risk:** `HQ = ADD / RfD` (or `EC / RfC`); `HI = Σ HQ` across compatible toxicological endpoints; `ILCR = LADD × CSF`.
                - **5-Status Classification:**
                  - `Low`: `HQ ≤ 0.5` and `ILCR < 1E-6` (and medium ratio `< 1.0`)
                  - `Moderate`: `0.5 < HQ ≤ 1.0` or `1E-6 ≤ ILCR ≤ 1E-4`
                  - `High`: `HQ > 1.0` or `ILCR > 1E-4`
                  - `Further Investigation Required`: `HQ ≤ 0.5` while concentration `≥` medium benchmark
                  - `Insufficient Scientific Data`: Missing validated route-specific `RfD/RfC/CSF/IUR` or dermal factors (e.g., Lead)
                """
            )
    with m2:
        with st.container(border=True):
            render_section_title("Technologies Used & Screening Limitations")
            st.markdown(
                """
                **Technology Stack:** Python `3.14`, Streamlit (UI), Pandas (data processing), OpenPyXL (5-sheet Excel export), ReportLab (structured PDF reports), and Plotly (visualizations). Runs 100% locally with zero external APIs.

                **Limitations & Academic Scope:**
                - Preliminary screening outputs are **not** certified environmental assessments, medical diagnoses, or regulatory compliance rulings (`HQ ≤ 1` does not prove complete safety).
                - Uses deterministic receptor defaults rather than probabilistic Monte Carlo simulation or biokinetic blood-lead modeling (e.g., IEUBK / ALM).
                - Does not model inter-media fate and transport (e.g., soil/water volatilization into indoor air).
                - Non-cancer screening applies chronic `RfD`/`RfC` benchmarks when separate subchronic toxicity values are unavailable.
                """
            )
