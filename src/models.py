"""Data models and domain constants for the Environmental Risk Assessment Calculator."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

CONTAMINANT_EXAMPLES: list[str] = [
    "Lead",
    "Arsenic",
    "Mercury",
    "Cadmium",
    "Chromium (VI)",
    "Benzene",
    "Toluene",
    "Nitrate",
    "Copper",
]

CONCENTRATION_UNITS: list[str] = [
    "mg/L",
    "µg/L",
    "mg/kg",
    "µg/kg",
    "mg/m³",
    "µg/m³",
]

EXPOSURE_PATHWAYS: list[str] = [
    "Ingestion",
    "Drinking contaminated water",
    "Inhalation",
    "Dermal contact",
    "Consumption of contaminated food",
]

LEGACY_PATHWAY_ALIASES: dict[str, str] = {
    "Direct ingestion": "Ingestion",
}

PATHWAY_DESCRIPTIONS: dict[str, str] = {
    "Ingestion": (
        "Direct or incidental swallowing of contaminated soil, sediment, or surface/groundwater "
        "(uses incidental ingestion assumptions, distinct from daily drinking water intake)."
    ),
    "Drinking contaminated water": (
        "Routine consumption of contaminated groundwater or surface water as a drinking source "
        "(default adult screening intake: 2.0 L/day)."
    ),
    "Inhalation": (
        "Breathing airborne vapors, gases, or particulates from contaminated air "
        "(evaluated using air concentration benchmarks and inhalation RfC)."
    ),
    "Dermal contact": (
        "Direct skin contact with contaminated soil or water; screened cautiously against medium "
        "benchmarks because dermal absorption depends on chemical-specific permeability."
    ),
    "Consumption of contaminated food": (
        "Dietary intake of contaminated crops, fish, or food items "
        "(default illustrative staple food intake: 0.2 kg/day)."
    ),
}

DURATION_UNITS: list[str] = [
    "days",
    "months",
    "years",
]

AFFECTED_MEDIA: list[str] = [
    "Soil",
    "Groundwater",
    "Surface water",
    "Air",
    "Food",
    "Other",
]

RISK_LEVEL_LOW = "LOW"
RISK_LEVEL_MODERATE = "MODERATE"
RISK_LEVEL_HIGH = "HIGH"
RISK_LEVEL_INSUFFICIENT = "INSUFFICIENT_DATA"
RISK_LEVEL_INVESTIGATION = "FURTHER_INVESTIGATION"

RISK_LABELS: dict[str, str] = {
    RISK_LEVEL_LOW: "Preliminary Screening Concern: Low",
    RISK_LEVEL_MODERATE: "Preliminary Screening Concern: Moderate",
    RISK_LEVEL_HIGH: "Preliminary Screening Concern: High",
    RISK_LEVEL_INSUFFICIENT: "Insufficient Scientific Data",
    RISK_LEVEL_INVESTIGATION: "Further Investigation Required",
}

INSUFFICIENT_DATA_MESSAGE = (
    "Insufficient scientific reference data for a validated quantitative risk assessment."
)

# Media groupings for unit normalization and pathway compatibility checks
WATER_MEDIA = {"Groundwater", "Surface water"}
SOLID_MEDIA = {"Soil", "Food"}
AIR_MEDIA = {"Air"}


def map_medium_category(medium: str) -> Optional[str]:
    """Map an affected medium option to its reference-library category key."""
    if medium in WATER_MEDIA:
        return "water"
    if medium == "Soil":
        return "soil"
    if medium == "Food":
        return "food"
    if medium == "Air":
        return "air"
    return None

UNIT_MEDIA_HINTS: dict[str, set[str]] = {
    "mg/L": WATER_MEDIA | {"Other"},
    "µg/L": WATER_MEDIA | {"Other"},
    "mg/kg": SOLID_MEDIA | {"Other"},
    "µg/kg": SOLID_MEDIA | {"Other"},
    "mg/m³": AIR_MEDIA | {"Other"},
    "µg/m³": AIR_MEDIA | {"Other"},
}


@dataclass
class AssessmentInput:
    """Validated user inputs representing a documented contamination case."""

    contaminant_name: str
    concentration: float
    concentration_unit: str
    exposure_pathway: str
    exposure_duration: float
    duration_unit: str
    affected_medium: str
    medium_category: str = ""
    is_sample_demo: bool = False
    notes: str = ""
    exposure_assumptions: Optional[dict[str, Any]] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AssessmentInput":
        medium = str(data["affected_medium"])
        cat = str(data.get("medium_category") or (medium if medium in AFFECTED_MEDIA else "Other"))
        return cls(
            contaminant_name=str(data["contaminant_name"]),
            concentration=float(data["concentration"]),
            concentration_unit=str(data["concentration_unit"]),
            exposure_pathway=LEGACY_PATHWAY_ALIASES.get(str(data["exposure_pathway"]), str(data["exposure_pathway"])),
            exposure_duration=float(data["exposure_duration"]),
            duration_unit=str(data["duration_unit"]),
            affected_medium=medium,
            medium_category=cat,
            is_sample_demo=bool(data.get("is_sample_demo", False)),
            notes=str(data.get("notes", "")),
            exposure_assumptions=data.get("exposure_assumptions"),
        )


@dataclass
class ExposureIndicators:
    """Calculated exposure metrics and reference comparisons for a case."""

    normalized_concentration: float
    normalized_unit: str
    exposure_duration_days: float
    duration_classification: str
    pathway_medium_compatibility: str
    reference_guideline_value: Optional[float] = None
    reference_guideline_unit: Optional[str] = None
    reference_guideline_source: Optional[str] = None
    guideline_ratio: Optional[float] = None
    reference_dose_rfd: Optional[float] = None
    reference_dose_unit: Optional[str] = None
    reference_dose_source: Optional[str] = None
    estimated_daily_intake: Optional[float] = None
    estimated_daily_intake_unit: Optional[str] = None
    screening_hazard_quotient: Optional[float] = None
    ladd: Optional[float] = None
    ladd_unit: Optional[str] = None
    inhalation_ec_nc: Optional[float] = None
    inhalation_ec_nc_unit: Optional[str] = None
    cancer_slope_factor: Optional[float] = None
    cancer_slope_unit: Optional[str] = None
    cancer_slope_source: Optional[str] = None
    lifetime_cancer_risk: Optional[float] = None
    target_endpoint: Optional[str] = None
    formula_noncancer: str = ""
    substituted_noncancer: str = ""
    formula_cancer: str = ""
    substituted_cancer: str = ""
    hq_formula: str = ""
    hq_substituted: str = ""
    cr_formula: str = ""
    cr_substituted: str = ""
    missing_parameters: list[str] = field(default_factory=list)
    exposure_parameters_detail: dict[str, Any] = field(default_factory=dict)
    formula_ids: list[str] = field(default_factory=list)
    reference_db_version: str = "2024.1-WHO-EPA-ATSDR"
    assumptions_used: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExposureIndicators":
        return cls(
            normalized_concentration=float(data["normalized_concentration"]),
            normalized_unit=str(data["normalized_unit"]),
            exposure_duration_days=float(data["exposure_duration_days"]),
            duration_classification=str(data["duration_classification"]),
            pathway_medium_compatibility=str(data["pathway_medium_compatibility"]),
            reference_guideline_value=data.get("reference_guideline_value"),
            reference_guideline_unit=data.get("reference_guideline_unit"),
            reference_guideline_source=data.get("reference_guideline_source"),
            guideline_ratio=data.get("guideline_ratio"),
            reference_dose_rfd=data.get("reference_dose_rfd"),
            reference_dose_unit=data.get("reference_dose_unit"),
            reference_dose_source=data.get("reference_dose_source"),
            estimated_daily_intake=data.get("estimated_daily_intake"),
            estimated_daily_intake_unit=data.get("estimated_daily_intake_unit"),
            screening_hazard_quotient=data.get("screening_hazard_quotient"),
            ladd=data.get("ladd"),
            ladd_unit=data.get("ladd_unit"),
            inhalation_ec_nc=data.get("inhalation_ec_nc"),
            inhalation_ec_nc_unit=data.get("inhalation_ec_nc_unit"),
            cancer_slope_factor=data.get("cancer_slope_factor"),
            cancer_slope_unit=data.get("cancer_slope_unit"),
            cancer_slope_source=data.get("cancer_slope_source"),
            lifetime_cancer_risk=data.get("lifetime_cancer_risk"),
            target_endpoint=data.get("target_endpoint"),
            formula_noncancer=str(data.get("formula_noncancer", "")),
            substituted_noncancer=str(data.get("substituted_noncancer", "")),
            formula_cancer=str(data.get("formula_cancer", "")),
            substituted_cancer=str(data.get("substituted_cancer", "")),
            hq_formula=str(data.get("hq_formula", "")),
            hq_substituted=str(data.get("hq_substituted", "")),
            cr_formula=str(data.get("cr_formula", "")),
            cr_substituted=str(data.get("cr_substituted", "")),
            missing_parameters=list(data.get("missing_parameters", [])),
            exposure_parameters_detail=dict(data.get("exposure_parameters_detail", {})),
            formula_ids=list(data.get("formula_ids", [])),
            reference_db_version=str(data.get("reference_db_version", "2024.1-WHO-EPA-ATSDR")),
            assumptions_used=list(data.get("assumptions_used", [])),
        )


@dataclass
class AssessmentResult:
    """Complete structured output of an exposure and screening risk assessment."""

    assessment_id: str
    timestamp: str
    inputs: AssessmentInput
    indicators: ExposureIndicators
    risk_level: str
    risk_label: str
    has_sufficient_data: bool
    insufficient_data_message: Optional[str]
    explanation: str
    precautionary_actions: list[str] = field(default_factory=list)
    further_investigation: list[str] = field(default_factory=list)
    methodology_notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "assessment_id": self.assessment_id,
            "timestamp": self.timestamp,
            "inputs": self.inputs.to_dict(),
            "indicators": self.indicators.to_dict(),
            "risk_level": self.risk_level,
            "risk_label": self.risk_label,
            "has_sufficient_data": self.has_sufficient_data,
            "insufficient_data_message": self.insufficient_data_message,
            "explanation": self.explanation,
            "precautionary_actions": list(self.precautionary_actions),
            "further_investigation": list(self.further_investigation),
            "methodology_notes": list(self.methodology_notes),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AssessmentResult":
        return cls(
            assessment_id=str(data["assessment_id"]),
            timestamp=str(data["timestamp"]),
            inputs=AssessmentInput.from_dict(data["inputs"]),
            indicators=ExposureIndicators.from_dict(data["indicators"]),
            risk_level=str(data["risk_level"]),
            risk_label=str(data["risk_label"]),
            has_sufficient_data=bool(data["has_sufficient_data"]),
            insufficient_data_message=data.get("insufficient_data_message"),
            explanation=str(data["explanation"]),
            precautionary_actions=list(data.get("precautionary_actions", [])),
            further_investigation=list(data.get("further_investigation", [])),
            methodology_notes=list(data.get("methodology_notes", [])),
        )
