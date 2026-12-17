"""Scientific exposure and risk calculation engine package."""

from risk_engine.exposure_calculations import (
    ExposureAssumptions,
    ExposureCalculationResult,
    calculate_exposure,
    default_assumptions_for_pathway,
)
from risk_engine.risk_calculations import (
    HazardIndexGroup,
    RiskCalculationResult,
    calculate_hazard_index,
    calculate_risk_metrics,
)
from risk_engine.risk_interpretation import (
    STATUS_HIGH,
    STATUS_INSUFFICIENT,
    STATUS_INVESTIGATION,
    STATUS_LOW,
    STATUS_MODERATE,
    InterpretationResult,
    interpret_risk,
)
from risk_engine.toxicity_database import (
    ContaminantToxicityProfile,
    ToxicityReference,
    ToxicityReferenceDatabase,
)
from risk_engine.unit_conversion import (
    NormalizedDuration,
    NormalizedQuantity,
    convert_concentration,
    convert_duration,
)

__all__ = [
    "ContaminantToxicityProfile",
    "ExposureAssumptions",
    "ExposureCalculationResult",
    "HazardIndexGroup",
    "InterpretationResult",
    "NormalizedDuration",
    "NormalizedQuantity",
    "RiskCalculationResult",
    "STATUS_HIGH",
    "STATUS_INSUFFICIENT",
    "STATUS_INVESTIGATION",
    "STATUS_LOW",
    "STATUS_MODERATE",
    "ToxicityReference",
    "ToxicityReferenceDatabase",
    "calculate_exposure",
    "calculate_hazard_index",
    "calculate_risk_metrics",
    "convert_concentration",
    "convert_duration",
    "default_assumptions_for_pathway",
    "interpret_risk",
]
