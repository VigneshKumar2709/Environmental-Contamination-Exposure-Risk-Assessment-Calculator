"""Transparent screening risk interpretation and status classification."""

from __future__ import annotations

from dataclasses import dataclass, field

from risk_engine.exposure_calculations import ExposureCalculationResult
from risk_engine.risk_calculations import RiskCalculationResult

STATUS_LOW = "Preliminary Screening Concern: Low"
STATUS_MODERATE = "Preliminary Screening Concern: Moderate"
STATUS_HIGH = "Preliminary Screening Concern: High"
STATUS_INSUFFICIENT = "Insufficient Scientific Data"
STATUS_INVESTIGATION = "Further Investigation Required"

STATUS_TO_CODE: dict[str, str] = {
    STATUS_LOW: "LOW",
    STATUS_MODERATE: "MODERATE",
    STATUS_HIGH: "HIGH",
    STATUS_INSUFFICIENT: "INSUFFICIENT_DATA",
    STATUS_INVESTIGATION: "FURTHER_INVESTIGATION",
}


@dataclass
class InterpretationResult:
    """Structured risk status, rationale, and recommendations."""

    status_code: str
    status_label: str
    has_sufficient_data: bool
    explanation: str
    precautionary_actions: list[str] = field(default_factory=list)
    further_investigation: list[str] = field(default_factory=list)


def interpret_risk(
    contaminant_name: str,
    exposure: ExposureCalculationResult,
    risk: RiskCalculationResult,
    compatibility_note: str,
) -> InterpretationResult:
    """Classify screening status strictly from calculated risk outputs and data sufficiency."""
    hq = risk.hazard_quotient
    cr = risk.cancer_risk
    g_ratio = risk.guideline_ratio

    # Case 1: Insufficient quantitative toxicity or exposure parameters for HQ and Cancer Risk
    if hq is None and cr is None:
        missing_txt = (
            "; ".join(dict.fromkeys(risk.missing_parameters))
            if risk.missing_parameters
            else "Validated route-specific toxicity reference values (RfD/RfC/CSF/IUR) are unavailable."
        )
        parts = [
            f"Insufficient scientific reference data for a validated quantitative risk assessment of {contaminant_name} "
            f"via {exposure.pathway} in {exposure.medium}.",
            f"Missing parameters: {missing_txt}.",
        ]
        if exposure.cdi_add is not None:
            parts.append(
                f"Exposure dose was computed ({exposure.cdi_add:.6g} {exposure.cdi_add_unit}), "
                "but no scientifically established RfD/CSF exists to derive an HQ or Cancer Risk without fabricating toxicity values."
            )
        if g_ratio is not None and risk.guideline_ref is not None:
            parts.append(
                f"For preliminary environmental context only, the concentration is {g_ratio:.2f}× the "
                f"{risk.guideline_ref.organization} benchmark ({risk.guideline_ref.value:g} {risk.guideline_ref.unit}; "
                f"{risk.guideline_ref.notes or risk.guideline_ref.source_document})."
            )
        parts.append(
            "A result indicating insufficient scientific data is reported instead of an arbitrary risk score."
        )
        return InterpretationResult(
            status_code=STATUS_TO_CODE[STATUS_INSUFFICIENT],
            status_label=STATUS_INSUFFICIENT,
            has_sufficient_data=False,
            explanation=" ".join(parts),
            precautionary_actions=[
                f"Avoid unverified assumptions about safety for {contaminant_name} in {exposure.medium}.",
                "Restrict unnecessary exposure pending accredited laboratory confirmation and specialist review.",
            ],
            further_investigation=[
                f"Consult primary toxicological agencies (US EPA IRIS, WHO, ATSDR) or biokinetic models (e.g., IEUBK for Lead) for '{contaminant_name}'.",
                "Supply validated route-specific exposure or toxicity parameters if site-specific values are available.",
            ],
        )

    # Case 2: Quantitative HQ and/or Cancer Risk calculated
    exceeds_hq = hq is not None and hq > 1.0
    exceeds_cr = cr is not None and cr > 1e-4
    moderate_hq = hq is not None and 0.5 < hq <= 1.0
    moderate_cr = cr is not None and 1e-6 <= cr <= 1e-4

    if exceeds_hq or exceeds_cr:
        status = STATUS_HIGH
        precautions = [
            f"Reduce or interrupt {exposure.pathway.lower()} involving the affected {exposure.medium.lower()} until verified by specialists.",
            "Provide safe alternative water, food, or engineering controls especially for children and sensitive populations.",
        ]
        investigation = [
            "Perform priority confirmatory sampling with accredited analytical QA/QC.",
            "Conduct a site-specific Human Health Risk Assessment (HHRA) refining receptor, frequency, and bioavailability assumptions.",
        ]
    elif moderate_hq or moderate_cr:
        status = STATUS_MODERATE
        precautions = [
            f"Limit prolonged {exposure.pathway.lower()} from the affected {exposure.medium.lower()} pending confirmatory testing.",
            "Monitor vulnerable receptors (children, pregnant individuals) where exposure may be ongoing.",
        ]
        investigation = [
            "Conduct multi-point confirmatory sampling to assess temporal and spatial variability.",
            "Verify site-specific exposure frequency, intake rates, and chemical speciation.",
        ]
    elif g_ratio is not None and g_ratio >= 1.0:
        status = STATUS_INVESTIGATION
        precautions = [
            f"Exercise caution with {exposure.pathway.lower()} from {exposure.medium.lower()} because the concentration meets or exceeds an environmental screening benchmark.",
        ]
        investigation = [
            "Evaluate why the concentration meets/exceeds the medium benchmark while default HQ remains below 1.0 (e.g., sensitive receptors, alternative endpoints).",
            "Conduct confirmatory laboratory sampling and regulatory guidance review.",
        ]
    else:
        status = STATUS_LOW
        precautions = [
            "Continue routine monitoring to verify concentrations remain below screening levels.",
            "Remember that HQ ≤ 1 under default screening assumptions does not guarantee complete safety for all individuals.",
        ]
        investigation = [
            "Review analytical detection limits and evaluate sensitive subpopulations if exposure conditions change.",
        ]

    exp_parts = [
        f"Quantitative screening for {contaminant_name} ({exposure.normalized_concentration.original_value:g} "
        f"{exposure.normalized_concentration.original_unit}, normalized to "
        f"{exposure.normalized_concentration.normalized_value:g} {exposure.normalized_concentration.normalized_unit}) "
        f"in {exposure.medium} via {exposure.pathway} over {exposure.normalized_duration.original_value:g} "
        f"{exposure.normalized_duration.original_unit} ({exposure.normalized_duration.days:g} days)."
    ]
    if risk.hq_interpretation:
        exp_parts.append(risk.hq_interpretation)
    if risk.cr_interpretation:
        exp_parts.append(risk.cr_interpretation)
    if g_ratio is not None and risk.guideline_ref is not None:
        exp_parts.append(
            f"Medium Benchmark Ratio: {g_ratio:.2f}× ({risk.guideline_ref.value:g} {risk.guideline_ref.unit}, "
            f"{risk.guideline_ref.citation()})."
        )
    if risk.missing_parameters:
        exp_parts.append(f"Partial parameter note: missing {', '.join(dict.fromkeys(risk.missing_parameters))}.")
    if compatibility_note:
        exp_parts.append(compatibility_note)
    exp_parts.append(
        "This screening classification depends on the stated exposure assumptions and is not a medical diagnosis or regulatory ruling."
    )

    return InterpretationResult(
        status_code=STATUS_TO_CODE[status],
        status_label=status,
        has_sufficient_data=True,
        explanation=" ".join(exp_parts),
        precautionary_actions=precautions,
        further_investigation=investigation,
    )
