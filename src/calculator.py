"""Orchestrates validation, risk_engine modules, and structured AssessmentResult generation."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from risk_engine.exposure_calculations import (
    ExposureAssumptions,
    calculate_exposure,
    default_assumptions_for_pathway,
)
from risk_engine.risk_calculations import calculate_risk_metrics
from risk_engine.risk_interpretation import interpret_risk
from risk_engine.unit_conversion import convert_concentration, convert_duration
from src.models import (
    INSUFFICIENT_DATA_MESSAGE,
    LEGACY_PATHWAY_ALIASES,
    AssessmentInput,
    AssessmentResult,
    ExposureIndicators,
    map_medium_category,
)
from src.reference_data import ReferenceDataManager
from src.validation import InputValidationError, validate_raw_form_inputs


def validate_inputs(data: AssessmentInput) -> AssessmentInput:
    """Validate all five primary case-study parameters and unit compatibility."""
    is_custom = data.medium_category == "Other" or (
        data.affected_medium not in {"Soil", "Groundwater", "Surface water", "Air", "Food"}
    )
    if data.affected_medium == "Other" and not is_custom:
        is_custom = True

    medium_choice = "Other" if is_custom else data.affected_medium
    custom_raw = "" if data.affected_medium == "Other" else (data.affected_medium if is_custom else "")

    res = validate_raw_form_inputs(
        contaminant_name=data.contaminant_name,
        concentration_raw=data.concentration,
        concentration_unit=data.concentration_unit,
        exposure_pathway=data.exposure_pathway,
        exposure_duration_raw=data.exposure_duration,
        duration_unit=data.duration_unit,
        affected_medium_choice=medium_choice,
        custom_medium_raw=custom_raw,
        is_sample_demo=data.is_sample_demo,
        notes=data.notes,
    )
    if not res.is_valid or res.cleaned_input is None:
        first_msg = (
            next(iter(res.field_errors.values()), None)
            or (res.general_errors[0] if res.general_errors else "Invalid assessment input.")
        )
        raise InputValidationError(first_msg, field_errors=res.field_errors)
    res.cleaned_input.exposure_assumptions = data.exposure_assumptions
    return res.cleaned_input


def normalize_concentration(value: float, unit: str) -> tuple[float, str]:
    """Normalize concentration to standard base units via risk_engine.unit_conversion."""
    norm = convert_concentration(value, unit)
    return norm.normalized_value, norm.normalized_unit


def normalize_duration_days(duration: float, unit: str) -> float:
    """Convert exposure duration in days, months, or years into days."""
    return convert_duration(duration, unit).days


def classify_duration(duration_days: float) -> str:
    """Categorize exposure duration into standard toxicological screening windows."""
    if duration_days < 14.0:
        return "Acute (< 14 days)"
    if duration_days < 365.0:
        return "Subchronic (14–364 days)"
    return "Chronic (≥ 1 year)"


def _assess_pathway_medium_compatibility(pathway: str, medium: str, medium_category: str = "") -> str:
    canonical = LEGACY_PATHWAY_ALIASES.get(pathway, pathway)
    compatible_pairs = {
        ("Drinking contaminated water", "Groundwater"),
        ("Drinking contaminated water", "Surface water"),
        ("Ingestion", "Soil"),
        ("Ingestion", "Food"),
        ("Ingestion", "Groundwater"),
        ("Ingestion", "Surface water"),
        ("Consumption of contaminated food", "Food"),
        ("Inhalation", "Air"),
        ("Dermal contact", "Soil"),
        ("Dermal contact", "Groundwater"),
        ("Dermal contact", "Surface water"),
    }
    if medium == "Other" or medium_category == "Other":
        return "Unverified (Other/Custom medium)"
    if (canonical, medium) in compatible_pairs:
        return "Compatible"
    return "Atypical"


def _merge_assumptions(
    defaults: ExposureAssumptions,
    overrides: Optional[dict],
) -> ExposureAssumptions:
    """Overlay user-provided exposure parameters onto reference defaults with origin tracking."""
    if not overrides:
        return defaults

    merged = ExposureAssumptions.from_dict(defaults.to_dict())
    merged.parameter_sources = dict(defaults.parameter_sources)
    if overrides.get("receptor_profile"):
        merged.receptor_profile = str(overrides["receptor_profile"])

    numeric_fields = [
        "body_weight_kg",
        "exposure_frequency_days_year",
        "lifetime_years",
        "averaging_time_noncancer_days",
        "averaging_time_cancer_days",
        "ingestion_rate",
        "inhalation_rate_m3_day",
        "exposure_time_hours_day",
        "dermal_surface_area_cm2",
        "soil_adherence_mg_cm2",
        "dermal_event_hours",
        "dermal_events_per_day",
        "dermal_abs_fraction",
        "dermal_kp_cm_hr",
    ]
    for field_name in numeric_fields:
        val = overrides.get(field_name)
        if val is not None:
            fval = float(val)
            default_val = getattr(defaults, field_name)
            setattr(merged, field_name, fval)
            if default_val is None or abs(fval - float(default_val)) > 1e-12:
                merged.parameter_sources[field_name] = "User-provided"

    # Keep AT_cancer synchronized with lifetime_years unless explicitly overridden
    if overrides.get("lifetime_years") is not None and overrides.get("averaging_time_cancer_days") is None:
        merged.averaging_time_cancer_days = float(merged.lifetime_years) * 365.0
        merged.parameter_sources["averaging_time_cancer_days"] = (
            f"Derived: {merged.lifetime_years:g} yr x 365 d/yr"
        )
    return merged


def _sigfig(value: Optional[float], digits: int = 8) -> Optional[float]:
    """Round to significant figures so tiny positive doses never underflow to 0.0."""
    if value is None:
        return None
    if value == 0.0:
        return 0.0
    return float(f"{value:.{digits}g}")


def run_assessment(
    inputs: AssessmentInput,
    reference_manager: Optional[ReferenceDataManager] = None,
) -> AssessmentResult:
    """Execute the complete transparent exposure and risk assessment workflow."""
    inputs = validate_inputs(inputs)
    ref_mgr = reference_manager or ReferenceDataManager()

    norm_conc = convert_concentration(float(inputs.concentration), inputs.concentration_unit)
    norm_dur = convert_duration(float(inputs.exposure_duration), inputs.duration_unit)
    duration_class = classify_duration(norm_dur.days)
    compatibility = _assess_pathway_medium_compatibility(
        inputs.exposure_pathway, inputs.affected_medium, inputs.medium_category
    )
    medium_cat = map_medium_category(inputs.affected_medium)

    ref_entry = ref_mgr.lookup_raw(inputs.contaminant_name)
    guideline_ref = ref_mgr.get_medium_benchmark(ref_entry, medium_cat) if ref_entry else None
    tox_refs = (
        ref_mgr.get_route_toxicity_references(ref_entry, inputs.exposure_pathway, medium_cat)
        if ref_entry
        else {
            "noncancer_ref": None,
            "cancer_ref": None,
            "dermal_abs_soil": None,
            "dermal_kp_water_cm_hr": None,
            "toxicity_note": "",
        }
    )

    profile = (inputs.exposure_assumptions or {}).get("receptor_profile", "Adult (Default)")
    default_assump = default_assumptions_for_pathway(
        pathway=inputs.exposure_pathway,
        medium=inputs.affected_medium,
        duration_years=norm_dur.years,
        receptor_profile=profile,
        tox_refs=tox_refs,
    )
    assumptions = _merge_assumptions(default_assump, inputs.exposure_assumptions)

    exposure_res = calculate_exposure(
        pathway=inputs.exposure_pathway,
        medium=inputs.affected_medium,
        norm_conc=norm_conc,
        norm_dur=norm_dur,
        assumptions=assumptions,
    )

    risk_res = calculate_risk_metrics(
        exposure=exposure_res,
        guideline_ref=guideline_ref,
        noncancer_ref=tox_refs.get("noncancer_ref"),
        cancer_ref=tox_refs.get("cancer_ref"),
    )
    if not ref_entry:
        risk_res.missing_parameters.insert(
            0, f"Toxicity database entry for '{inputs.contaminant_name}'"
        )

    compat_note = (
        "Affected medium is custom/unverified; medium-specific benchmarks could not be matched."
        if compatibility.startswith("Unverified")
        else ""
    )
    interp = interpret_risk(
        contaminant_name=inputs.contaminant_name,
        exposure=exposure_res,
        risk=risk_res,
        compatibility_note=compat_note,
    )

    noncancer_ref = risk_res.noncancer_ref
    cancer_ref = risk_res.cancer_ref

    assumptions_list = [
        f"{k}: {getattr(assumptions, k)} ({src})"
        for k, src in assumptions.parameter_sources.items()
        if getattr(assumptions, k, None) is not None
    ]
    methodology_notes = [
        "Unit normalization strictly preserves physical phases (mg/L, mg/kg, or mg/m³).",
        "Exposures follow US EPA RAGS pathway-specific equations (CDI/ADD, LADD, Inhalation EC, or Dermal DAD).",
    ] + list(exposure_res.notes)
    if tox_refs.get("toxicity_note"):
        methodology_notes.append(str(tox_refs["toxicity_note"]))

    formula_ids: list[str] = []
    if exposure_res.formula_noncancer:
        formula_ids.append(f"EXPOSURE_{inputs.exposure_pathway.upper().replace(' ', '_')}")
    if exposure_res.formula_cancer:
        formula_ids.append("LADD_LIFETIME")
    if risk_res.hq_formula:
        formula_ids.append("HQ_NONCANCER")
    if risk_res.cr_formula:
        formula_ids.append("ILCR_CANCER")
    if risk_res.guideline_formula:
        formula_ids.append("BENCHMARK_RATIO")

    indicators = ExposureIndicators(
        normalized_concentration=_sigfig(norm_conc.normalized_value, 8) or 0.0,
        normalized_unit=norm_conc.normalized_unit,
        exposure_duration_days=_sigfig(norm_dur.days, 8) or 0.0,
        duration_classification=duration_class,
        pathway_medium_compatibility=compatibility,
        reference_guideline_value=guideline_ref.value if guideline_ref else None,
        reference_guideline_unit=guideline_ref.unit if guideline_ref else None,
        reference_guideline_source=guideline_ref.citation() if guideline_ref else None,
        guideline_ratio=risk_res.guideline_ratio,
        reference_dose_rfd=noncancer_ref.value if noncancer_ref else None,
        reference_dose_unit=noncancer_ref.unit if noncancer_ref else None,
        reference_dose_source=noncancer_ref.citation() if noncancer_ref else None,
        estimated_daily_intake=_sigfig(exposure_res.cdi_add, 8),
        estimated_daily_intake_unit=exposure_res.cdi_add_unit,
        screening_hazard_quotient=risk_res.hazard_quotient,
        ladd=_sigfig(exposure_res.ladd, 8),
        ladd_unit=exposure_res.ladd_unit,
        inhalation_ec_nc=_sigfig(exposure_res.inhalation_ec_nc, 8),
        inhalation_ec_nc_unit=exposure_res.inhalation_ec_nc_unit,
        cancer_slope_factor=cancer_ref.value if cancer_ref else None,
        cancer_slope_unit=cancer_ref.unit if cancer_ref else None,
        cancer_slope_source=cancer_ref.citation() if cancer_ref else None,
        lifetime_cancer_risk=risk_res.cancer_risk,
        target_endpoint=(
            noncancer_ref.target_endpoint
            if noncancer_ref
            else (cancer_ref.target_endpoint if cancer_ref else None)
        ),
        formula_noncancer=exposure_res.formula_noncancer,
        substituted_noncancer=exposure_res.substituted_noncancer,
        formula_cancer=exposure_res.formula_cancer,
        substituted_cancer=exposure_res.substituted_cancer,
        hq_formula=risk_res.hq_formula,
        hq_substituted=risk_res.hq_substituted,
        cr_formula=risk_res.cr_formula,
        cr_substituted=risk_res.cr_substituted,
        missing_parameters=list(dict.fromkeys(risk_res.missing_parameters)),
        exposure_parameters_detail=assumptions.to_dict(),
        formula_ids=formula_ids,
        reference_db_version="2024.1-WHO-EPA-ATSDR",
        assumptions_used=assumptions_list,
    )

    assessment_id = f"ERA-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

    return AssessmentResult(
        assessment_id=assessment_id,
        timestamp=timestamp,
        inputs=inputs,
        indicators=indicators,
        risk_level=interp.status_code,
        risk_label=interp.status_label,
        has_sufficient_data=interp.has_sufficient_data,
        insufficient_data_message=None if interp.has_sufficient_data else INSUFFICIENT_DATA_MESSAGE,
        explanation=interp.explanation,
        precautionary_actions=interp.precautionary_actions,
        further_investigation=interp.further_investigation,
        methodology_notes=methodology_notes,
    )
