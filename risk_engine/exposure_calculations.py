"""Pathway-specific deterministic exposure calculation models (US EPA RAGS)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from risk_engine.unit_conversion import NormalizedDuration, NormalizedQuantity

RECEPTOR_ADULT = "Adult (Default)"
RECEPTOR_CHILD = "Child (Default)"
RECEPTOR_CUSTOM = "Custom"

DEFAULT_LIFETIME_YEARS = 70.0
DEFAULT_RESIDENTIAL_EF_DAYS_YEAR = 350.0
DEFAULT_DRINKING_EF_DAYS_YEAR = 365.0


@dataclass
class ExposureAssumptions:
    """Pathway-specific exposure parameters with explicit origin tracking."""

    receptor_profile: str = RECEPTOR_ADULT
    body_weight_kg: float = 70.0
    exposure_frequency_days_year: float = 365.0
    lifetime_years: float = DEFAULT_LIFETIME_YEARS
    averaging_time_noncancer_days: Optional[float] = None
    averaging_time_cancer_days: float = DEFAULT_LIFETIME_YEARS * 365.0

    # Ingestion rates
    ingestion_rate: Optional[float] = None
    ingestion_rate_unit: str = ""

    # Inhalation parameters (RAGS Part F)
    inhalation_rate_m3_day: Optional[float] = None
    exposure_time_hours_day: Optional[float] = None

    # Dermal parameters (RAGS Part E)
    dermal_surface_area_cm2: Optional[float] = None
    soil_adherence_mg_cm2: Optional[float] = None
    dermal_event_hours: Optional[float] = None
    dermal_events_per_day: Optional[float] = None
    dermal_abs_fraction: Optional[float] = None
    dermal_kp_cm_hr: Optional[float] = None

    parameter_sources: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExposureAssumptions":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class ExposureCalculationResult:
    """Transparent exposure outputs with formulas, substituted values, and units."""

    pathway: str
    medium: str
    normalized_concentration: NormalizedQuantity
    normalized_duration: NormalizedDuration
    assumptions: ExposureAssumptions

    # Oral / Dermal dose outputs (mg/kg-day)
    cdi_add: Optional[float] = None
    cdi_add_unit: Optional[str] = None
    ladd: Optional[float] = None
    ladd_unit: Optional[str] = None

    # Inhalation exposure concentrations (mg/m³) per US EPA RAGS Part F
    inhalation_ec_nc: Optional[float] = None
    inhalation_ec_nc_unit: Optional[str] = None
    inhalation_ec_cancer: Optional[float] = None
    inhalation_ec_cancer_unit: Optional[str] = None

    formula_noncancer: str = ""
    substituted_noncancer: str = ""
    formula_cancer: str = ""
    substituted_cancer: str = ""
    missing_parameters: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def default_assumptions_for_pathway(
    pathway: str,
    medium: str,
    duration_years: float,
    receptor_profile: str = RECEPTOR_ADULT,
    tox_refs: Optional[dict[str, Any]] = None,
) -> ExposureAssumptions:
    """Build pathway-appropriate default assumptions with traceable citations."""
    is_child = receptor_profile == RECEPTOR_CHILD
    bw = 15.0 if is_child else 70.0
    bw_src = (
        "Default: US EPA Exposure Factors Handbook (child, 15 kg)"
        if is_child
        else "Default: US EPA RAGS / WHO (adult, 70 kg)"
    )

    at_nc = max(duration_years, 1e-6) * 365.0
    at_c = DEFAULT_LIFETIME_YEARS * 365.0
    sources: dict[str, str] = {
        "body_weight_kg": bw_src,
        "lifetime_years": "Default: US EPA RAGS Part A (70-year lifetime averaging)",
        "averaging_time_noncancer_days": "Derived: ED (years) x 365 days/year (US EPA RAGS)",
        "averaging_time_cancer_days": "Derived: 70 years x 365 days/year = 25,550 days (US EPA RAGS)",
    }

    assump = ExposureAssumptions(
        receptor_profile=receptor_profile,
        body_weight_kg=bw,
        averaging_time_noncancer_days=round(at_nc, 4),
        averaging_time_cancer_days=at_c,
        parameter_sources=sources,
    )

    if pathway == "Drinking contaminated water":
        assump.exposure_frequency_days_year = DEFAULT_DRINKING_EF_DAYS_YEAR
        assump.ingestion_rate = 1.0 if is_child else 2.0
        assump.ingestion_rate_unit = "L/day"
        sources["exposure_frequency_days_year"] = "Default: Daily residential drinking water (365 days/year)"
        sources["ingestion_rate"] = (
            "Default: US EPA Drinking Water Screening (1.0 L/day child)"
            if is_child
            else "Default: US EPA RAGS / WHO (2.0 L/day adult)"
        )
    elif pathway == "Ingestion":
        assump.exposure_frequency_days_year = DEFAULT_RESIDENTIAL_EF_DAYS_YEAR
        sources["exposure_frequency_days_year"] = "Default: US EPA Residential RME (350 days/year)"
        if medium == "Soil":
            assump.ingestion_rate = 0.0002 if is_child else 0.0001
            assump.ingestion_rate_unit = "kg/day"
            sources["ingestion_rate"] = (
                "Default: US EPA RAGS (200 mg/day child soil)"
                if is_child
                else "Default: US EPA RAGS (100 mg/day adult soil)"
            )
        elif medium == "Food":
            assump.ingestion_rate = 0.1 if is_child else 0.2
            assump.ingestion_rate_unit = "kg/day"
            sources["ingestion_rate"] = "Default: Illustrative food ingestion screening rate"
        else:
            assump.ingestion_rate = 0.025 if is_child else 0.05
            assump.ingestion_rate_unit = "L/day"
            sources["ingestion_rate"] = "Default: Illustrative incidental water ingestion rate"
    elif pathway == "Consumption of contaminated food":
        assump.exposure_frequency_days_year = DEFAULT_RESIDENTIAL_EF_DAYS_YEAR
        assump.ingestion_rate = 0.1 if is_child else 0.2
        assump.ingestion_rate_unit = "kg/day"
        sources["exposure_frequency_days_year"] = "Default: US EPA Residential RME (350 days/year)"
        sources["ingestion_rate"] = "Default: Illustrative staple food consumption rate"
    elif pathway == "Inhalation":
        assump.exposure_frequency_days_year = DEFAULT_RESIDENTIAL_EF_DAYS_YEAR
        assump.inhalation_rate_m3_day = 10.0 if is_child else 20.0
        assump.exposure_time_hours_day = 24.0
        sources["exposure_frequency_days_year"] = "Default: US EPA Residential RME (350 days/year)"
        sources["inhalation_rate_m3_day"] = "Default: US EPA RAGS (20 m³/day adult; 10 m³/day child)"
        sources["exposure_time_hours_day"] = "Default: US EPA RAGS Part F (24 hours/day residential)"
    elif pathway == "Dermal contact":
        assump.exposure_frequency_days_year = DEFAULT_RESIDENTIAL_EF_DAYS_YEAR
        sources["exposure_frequency_days_year"] = "Default: US EPA Residential RME (350 days/year)"
        if medium == "Soil":
            assump.dermal_surface_area_cm2 = 2800.0 if is_child else 5700.0
            assump.soil_adherence_mg_cm2 = 0.2 if is_child else 0.07
            sources["dermal_surface_area_cm2"] = (
                "Default: US EPA RAGS Part E Exhibit 3-5 (2,800 cm² child / 5,700 cm² adult)"
            )
            sources["soil_adherence_mg_cm2"] = (
                "Default: US EPA RAGS Part E Exhibit 3-5 (0.2 mg/cm² child / 0.07 mg/cm² adult)"
            )
            if tox_refs and tox_refs.get("dermal_abs_soil") is not None:
                assump.dermal_abs_fraction = float(tox_refs["dermal_abs_soil"])
                sources["dermal_abs_fraction"] = f"Database: {tox_refs.get('dermal_abs_source', 'US EPA RAGS Part E')}"
        elif medium in {"Groundwater", "Surface water"}:
            assump.dermal_surface_area_cm2 = 6600.0 if is_child else 18000.0
            assump.dermal_event_hours = 0.58
            assump.dermal_events_per_day = 1.0
            sources["dermal_surface_area_cm2"] = (
                "Default: US EPA RAGS Part E Exhibit 3-2 (6,600 cm² child / 18,000 cm² adult)"
            )
            sources["dermal_event_hours"] = "Default: US EPA RAGS Part E (0.58 hr/event residential bathing)"
            sources["dermal_events_per_day"] = "Default: US EPA RAGS Part E (1 event/day)"
            if tox_refs and tox_refs.get("dermal_kp_water_cm_hr") is not None:
                assump.dermal_kp_cm_hr = float(tox_refs["dermal_kp_water_cm_hr"])
                sources["dermal_kp_cm_hr"] = f"Database: {tox_refs.get('dermal_kp_source', 'US EPA RAGS Part E')}"

    return assump


def calculate_exposure(
    pathway: str,
    medium: str,
    norm_conc: NormalizedQuantity,
    norm_dur: NormalizedDuration,
    assumptions: ExposureAssumptions,
) -> ExposureCalculationResult:
    """Compute pathway-specific CDI/ADD, LADD, or inhalation EC with full formula trace."""
    c_val = norm_conc.normalized_value
    c_unit = norm_conc.normalized_unit
    ed_years = norm_dur.years
    ef = assumptions.exposure_frequency_days_year
    bw = assumptions.body_weight_kg
    at_nc = assumptions.averaging_time_noncancer_days or (ed_years * 365.0)
    at_c = assumptions.averaging_time_cancer_days

    res = ExposureCalculationResult(
        pathway=pathway,
        medium=medium,
        normalized_concentration=norm_conc,
        normalized_duration=norm_dur,
        assumptions=assumptions,
    )

    # 1. Ingestion Pathways (Drinking water, Soil ingestion, Food consumption, Incidental water)
    if pathway in {"Drinking contaminated water", "Ingestion", "Consumption of contaminated food"}:
        ir = assumptions.ingestion_rate
        ir_unit = assumptions.ingestion_rate_unit
        if ir is None or ir <= 0:
            res.missing_parameters.append("Ingestion rate (IR)")
            return res
        if bw <= 0 or at_nc <= 0:
            res.missing_parameters.append("Body weight (BW) or Averaging time (AT)")
            return res

        cdi = (c_val * ir * ef * ed_years) / (bw * at_nc)
        ladd = (c_val * ir * ef * ed_years) / (bw * at_c) if at_c > 0 else None

        res.cdi_add = cdi
        res.cdi_add_unit = "mg/kg-day"
        res.ladd = ladd
        res.ladd_unit = "mg/kg-day" if ladd is not None else None
        res.formula_noncancer = "CDI / ADD = (C × IR × EF × ED) / (BW × AT_nc)"
        res.substituted_noncancer = (
            f"({c_val:.6g} {c_unit} × {ir:.6g} {ir_unit} × {ef:.4g} d/yr × {ed_years:.4g} yr) / "
            f"({bw:.4g} kg × {at_nc:.4g} d) = {cdi:.6g} mg/kg-day"
        )
        if ladd is not None:
            res.formula_cancer = "LADD = (C × IR × EF × ED) / (BW × AT_cancer)"
            res.substituted_cancer = (
                f"({c_val:.6g} {c_unit} × {ir:.6g} {ir_unit} × {ef:.4g} d/yr × {ed_years:.4g} yr) / "
                f"({bw:.4g} kg × {at_c:.4g} d) = {ladd:.6g} mg/kg-day"
            )
        return res

    # 2. Inhalation Pathway (US EPA RAGS Part F)
    if pathway == "Inhalation":
        if c_unit != "mg/m³":
            res.missing_parameters.append("Airborne concentration in mg/m³ or µg/m³")
            return res
        et = assumptions.exposure_time_hours_day
        ir_air = assumptions.inhalation_rate_m3_day
        if et is None or et <= 0:
            res.missing_parameters.append("Exposure time (ET, hours/day)")
            return res

        at_nc_hours = ed_years * 365.0 * 24.0
        at_c_hours = assumptions.lifetime_years * 365.0 * 24.0
        ec_nc = (c_val * et * ef * ed_years) / at_nc_hours
        ec_c = (c_val * et * ef * ed_years) / at_c_hours if at_c_hours > 0 else None

        res.inhalation_ec_nc = ec_nc
        res.inhalation_ec_nc_unit = "mg/m³"
        res.inhalation_ec_cancer = ec_c
        res.inhalation_ec_cancer_unit = "mg/m³" if ec_c is not None else None
        res.formula_noncancer = "EC_nc = (C_air × ET × EF × ED) / (ED × 365 × 24)"
        res.substituted_noncancer = (
            f"({c_val:.6g} mg/m³ × {et:.4g} hr/d × {ef:.4g} d/yr × {ed_years:.4g} yr) / "
            f"({at_nc_hours:.6g} hr) = {ec_nc:.6g} mg/m³"
        )
        if ec_c is not None:
            res.formula_cancer = "EC_lifetime = (C_air × ET × EF × ED) / (LT × 365 × 24)"
            res.substituted_cancer = (
                f"({c_val:.6g} mg/m³ × {et:.4g} hr/d × {ef:.4g} d/yr × {ed_years:.4g} yr) / "
                f"({at_c_hours:.6g} hr) = {ec_c:.6g} mg/m³"
            )

        if ir_air is not None and ir_air > 0 and bw > 0 and at_nc > 0:
            add_inh = (c_val * ir_air * (et / 24.0) * ef * ed_years) / (bw * at_nc)
            res.cdi_add = add_inh
            res.cdi_add_unit = "mg/kg-day"
            if at_c > 0:
                res.ladd = (c_val * ir_air * (et / 24.0) * ef * ed_years) / (bw * at_c)
                res.ladd_unit = "mg/kg-day"
            res.notes.append(
                "Per US EPA RAGS Part F, inhalation HQ uses Exposure Concentration (EC / RfC) rather than inhaled mg/kg-day dose."
            )
        return res

    # 3. Dermal Contact Pathway (US EPA RAGS Part E)
    if pathway == "Dermal contact":
        sa = assumptions.dermal_surface_area_cm2
        if sa is None or sa <= 0:
            res.missing_parameters.append("Exposed skin surface area (SA, cm²)")

        if medium == "Soil":
            af = assumptions.soil_adherence_mg_cm2
            abs_d = assumptions.dermal_abs_fraction
            if af is None or af <= 0:
                res.missing_parameters.append("Soil-to-skin adherence factor (AF, mg/cm²)")
            if abs_d is None or abs_d <= 0:
                res.missing_parameters.append("Chemical-specific dermal absorption fraction (ABSd)")
            if res.missing_parameters:
                return res

            dad_nc = (c_val * 1e-6 * sa * af * abs_d * ef * ed_years) / (bw * at_nc)
            dad_c = (c_val * 1e-6 * sa * af * abs_d * ef * ed_years) / (bw * at_c) if at_c > 0 else None
            res.cdi_add = dad_nc
            res.cdi_add_unit = "mg/kg-day"
            res.ladd = dad_c
            res.ladd_unit = "mg/kg-day" if dad_c is not None else None
            res.formula_noncancer = "DAD_soil = (C_soil × 10^-6 kg/mg × SA × AF × ABSd × EF × ED) / (BW × AT_nc)"
            res.substituted_noncancer = (
                f"({c_val:.6g} mg/kg × 1e-6 × {sa:.4g} cm² × {af:.4g} mg/cm² × {abs_d:.4g} × {ef:.4g} d/yr × {ed_years:.4g} yr) / "
                f"({bw:.4g} kg × {at_nc:.4g} d) = {dad_nc:.6g} mg/kg-day"
            )
            if dad_c is not None:
                res.formula_cancer = "LADD_dermal = (C_soil × 10^-6 × SA × AF × ABSd × EF × ED) / (BW × AT_cancer)"
                res.substituted_cancer = (
                    f"({c_val:.6g} mg/kg × 1e-6 × {sa:.4g} × {af:.4g} × {abs_d:.4g} × {ef:.4g} × {ed_years:.4g}) / "
                    f"({bw:.4g} × {at_c:.4g}) = {dad_c:.6g} mg/kg-day"
                )
            return res

        if medium in {"Groundwater", "Surface water"}:
            kp = assumptions.dermal_kp_cm_hr
            t_ev = assumptions.dermal_event_hours
            ev = assumptions.dermal_events_per_day
            if kp is None or kp <= 0:
                res.missing_parameters.append("Chemical-specific dermal permeability coefficient (Kp, cm/hr)")
            if t_ev is None or t_ev <= 0:
                res.missing_parameters.append("Event duration (t_event, hours/event)")
            if ev is None or ev <= 0:
                res.missing_parameters.append("Event frequency (EV, events/day)")
            if res.missing_parameters:
                return res

            da_event = kp * c_val * 1e-3 * t_ev  # mg/cm²-event
            dad_nc = (da_event * ev * sa * ef * ed_years) / (bw * at_nc)
            dad_c = (da_event * ev * sa * ef * ed_years) / (bw * at_c) if at_c > 0 else None
            res.cdi_add = dad_nc
            res.cdi_add_unit = "mg/kg-day"
            res.ladd = dad_c
            res.ladd_unit = "mg/kg-day" if dad_c is not None else None
            res.formula_noncancer = "DA_event = Kp × C_water × 10^-3 L/cm³ × t_event; DAD_water = (DA_event × EV × SA × EF × ED) / (BW × AT_nc)"
            res.substituted_noncancer = (
                f"DA_event = {kp:.4g} × {c_val:.6g} × 1e-3 × {t_ev:.4g} = {da_event:.6g} mg/cm²-event; "
                f"DAD = {dad_nc:.6g} mg/kg-day"
            )
            if dad_c is not None:
                res.formula_cancer = "LADD_dermal = (DA_event × EV × SA × EF × ED) / (BW × AT_cancer)"
                res.substituted_cancer = f"= {dad_c:.6g} mg/kg-day"
            return res

        res.missing_parameters.append(f"Validated dermal exposure model for medium '{medium}'")
        return res

    res.missing_parameters.append(f"Exposure model for pathway '{pathway}'")
    return res
