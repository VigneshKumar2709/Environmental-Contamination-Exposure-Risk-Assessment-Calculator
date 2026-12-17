"""Quantitative risk calculations: Hazard Quotient, Hazard Index, and Cancer Risk."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional

from risk_engine.exposure_calculations import ExposureCalculationResult
from risk_engine.toxicity_database import ToxicityReference


@dataclass
class RiskCalculationResult:
    """Computed quantitative risk ratios with explicit formulas and missing items."""

    guideline_ref: Optional[ToxicityReference] = None
    guideline_ratio: Optional[float] = None
    guideline_formula: str = ""
    guideline_substituted: str = ""

    noncancer_ref: Optional[ToxicityReference] = None
    hazard_quotient: Optional[float] = None
    hq_formula: str = ""
    hq_substituted: str = ""
    hq_interpretation: str = ""

    cancer_ref: Optional[ToxicityReference] = None
    cancer_risk: Optional[float] = None
    cr_formula: str = ""
    cr_substituted: str = ""
    cr_interpretation: str = ""

    missing_parameters: list[str] = field(default_factory=list)


@dataclass
class HazardIndexGroup:
    """Compatible-endpoint cumulative Hazard Index (HI = sum of HQs)."""

    target_endpoint: str
    included_ids: list[str]
    contaminants: list[str]
    individual_hqs: list[float]
    hazard_index: float
    interpretation: str


def calculate_risk_metrics(
    exposure: ExposureCalculationResult,
    guideline_ref: Optional[ToxicityReference],
    noncancer_ref: Optional[ToxicityReference],
    cancer_ref: Optional[ToxicityReference],
) -> RiskCalculationResult:
    """Compute Guideline Ratio, Hazard Quotient (HQ), and Lifetime Cancer Risk (ILCR)."""
    out = RiskCalculationResult(
        guideline_ref=guideline_ref,
        noncancer_ref=noncancer_ref,
        cancer_ref=cancer_ref,
        missing_parameters=list(exposure.missing_parameters),
    )

    c_norm = exposure.normalized_concentration.normalized_value
    c_unit = exposure.normalized_concentration.normalized_unit

    # 1. Medium benchmark comparison (contextual indicator, not an RfD-based HQ)
    if guideline_ref and guideline_ref.unit == c_unit and guideline_ref.value > 0:
        g_ratio = c_norm / guideline_ref.value
        out.guideline_ratio = float(f"{g_ratio:.6g}") if g_ratio > 0 else 0.0
        out.guideline_formula = "Benchmark Ratio = C_normalized / Medium_Benchmark"
        out.guideline_substituted = (
            f"{c_norm:.6g} {c_unit} / {guideline_ref.value:.6g} {guideline_ref.unit} = {g_ratio:.4g}×"
        )

    # 2. Non-Cancer Hazard Quotient (HQ)
    if exposure.pathway == "Inhalation":
        if noncancer_ref is None:
            out.missing_parameters.append(
                f"Inhalation Reference Concentration (RfC) for {exposure.medium}"
            )
        elif exposure.inhalation_ec_nc is None:
            out.missing_parameters.append("Inhalation Exposure Concentration (EC_nc)")
        elif noncancer_ref.unit == exposure.inhalation_ec_nc_unit and noncancer_ref.value > 0:
            hq = exposure.inhalation_ec_nc / noncancer_ref.value
            out.hazard_quotient = float(f"{hq:.6g}") if hq > 0 else 0.0
            out.hq_formula = "HQ = EC_nc / RfC"
            out.hq_substituted = (
                f"{exposure.inhalation_ec_nc:.6g} {exposure.inhalation_ec_nc_unit} / "
                f"{noncancer_ref.value:.6g} {noncancer_ref.unit} = {hq:.4g}"
            )
    else:
        if noncancer_ref is None:
            out.missing_parameters.append(
                f"Route-appropriate Reference Dose ({'RfD_dermal' if exposure.pathway == 'Dermal contact' else 'Oral RfD'})"
            )
        elif exposure.cdi_add is None:
            if not exposure.missing_parameters:
                out.missing_parameters.append("Exposure dose (ADD / DAD)")
        elif noncancer_ref.value > 0:
            hq = exposure.cdi_add / noncancer_ref.value
            out.hazard_quotient = float(f"{hq:.6g}") if hq > 0 else 0.0
            dose_sym = "DAD" if exposure.pathway == "Dermal contact" else "ADD"
            ref_sym = noncancer_ref.parameter_type
            out.hq_formula = f"HQ = {dose_sym} / {ref_sym}"
            out.hq_substituted = (
                f"{exposure.cdi_add:.6g} mg/kg-day / "
                f"{noncancer_ref.value:.6g} {noncancer_ref.unit} = {hq:.4g}"
            )

    if out.hazard_quotient is not None:
        if out.hazard_quotient <= 1.0:
            out.hq_interpretation = (
                f"HQ = {out.hazard_quotient:.4f} (≤ 1): The calculated exposure does not exceed the "
                "selected reference dose/concentration under the stated assumptions. Note: HQ is a screening "
                "ratio, NOT a probability of illness, and HQ ≤ 1 does not prove the exposure is completely safe."
            )
        else:
            out.hq_interpretation = (
                f"HQ = {out.hazard_quotient:.4f} (> 1): The calculated exposure exceeds the selected "
                "reference dose/concentration under the stated assumptions and warrants further evaluation. "
                "Note: HQ is a screening ratio, NOT a probability of illness."
            )

    # 3. Lifetime Cancer Risk (ILCR)
    if cancer_ref is not None and cancer_ref.value > 0:
        if exposure.pathway == "Inhalation" and cancer_ref.unit == "(µg/m³)^-1":
            if exposure.inhalation_ec_cancer is not None:
                ec_ug_m3 = exposure.inhalation_ec_cancer * 1000.0
                ilcr = ec_ug_m3 * cancer_ref.value
                out.cancer_risk = ilcr
                out.cr_formula = "Cancer Risk = EC_lifetime (µg/m³) × Inhalation Unit Risk (IUR)"
                out.cr_substituted = (
                    f"{ec_ug_m3:.6g} µg/m³ × {cancer_ref.value:.6g} (µg/m³)^-1 = {ilcr:.3e}"
                )
        elif exposure.ladd is not None and cancer_ref.unit == "(mg/kg-day)^-1":
            ilcr = exposure.ladd * cancer_ref.value
            out.cancer_risk = ilcr
            out.cr_formula = f"Cancer Risk = LADD × {cancer_ref.parameter_type}"
            out.cr_substituted = (
                f"{exposure.ladd:.6g} mg/kg-day × {cancer_ref.value:.6g} (mg/kg-day)^-1 = {ilcr:.3e}"
            )

        if out.cancer_risk is not None:
            if out.cancer_risk < 1e-6:
                out.cr_interpretation = (
                    f"Estimated Incremental Lifetime Cancer Risk = {out.cancer_risk:.2e} (< 1.0E-6), "
                    "below the lower bound of the US EPA Superfund target risk range (1E-6 to 1E-4)."
                )
            elif out.cancer_risk <= 1e-4:
                out.cr_interpretation = (
                    f"Estimated Incremental Lifetime Cancer Risk = {out.cancer_risk:.2e} (1.0E-6 to 1.0E-4), "
                    "within the US EPA Superfund discretionary risk-management range requiring site context review."
                )
            else:
                out.cr_interpretation = (
                    f"Estimated Incremental Lifetime Cancer Risk = {out.cancer_risk:.2e} (> 1.0E-4), "
                    "exceeding the upper bound of the US EPA Superfund target risk range (1E-6 to 1E-4) "
                    "and requiring priority professional evaluation."
                )

    return out


def calculate_hazard_index(
    records: Iterable[tuple[str, str, Optional[float], Optional[str]]],
) -> tuple[list[HazardIndexGroup], list[str]]:
    """Sum compatible Hazard Quotients grouped strictly by target toxicological endpoint.

    Each input tuple: (assessment_id, contaminant_name, hazard_quotient, target_endpoint).
    Records without HQ or without an identifiable endpoint are excluded with explanation.
    """
    grouped: dict[str, list[tuple[str, str, float]]] = {}
    excluded: list[str] = []

    for aid, contam, hq, endpoint in records:
        if hq is None:
            excluded.append(f"{aid} ({contam}): No quantitative HQ available.")
            continue
        clean_ep = (endpoint or "").strip()
        if not clean_ep or clean_ep.lower() in {"unavailable", "general systemic toxicity", "media screening benchmark"}:
            excluded.append(
                f"{aid} ({contam}): Target toxicological endpoint unspecified; excluded to avoid combining incompatible endpoints."
            )
            continue
        grouped.setdefault(clean_ep, []).append((aid, contam, float(hq)))

    groups: list[HazardIndexGroup] = []
    for ep, items in grouped.items():
        if len(items) < 2:
            # Single record cannot form a multi-pathway/multi-contaminant HI sum, still note if desired
            continue
        hi_val = round(sum(x[2] for x in items), 4)
        interp = (
            f"Combined HI = {hi_val:.4f} (≤ 1) across {len(items)} compatible assessments sharing endpoint '{ep}'."
            if hi_val <= 1.0
            else f"Combined HI = {hi_val:.4f} (> 1) across {len(items)} compatible assessments sharing endpoint '{ep}'; warrants cumulative evaluation."
        )
        groups.append(
            HazardIndexGroup(
                target_endpoint=ep,
                included_ids=[x[0] for x in items],
                contaminants=[x[1] for x in items],
                individual_hqs=[x[2] for x in items],
                hazard_index=hi_val,
                interpretation=interp,
            )
        )
    return groups, excluded
