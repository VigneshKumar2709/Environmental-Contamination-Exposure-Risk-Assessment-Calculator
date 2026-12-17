"""Phase-safe concentration and exposure duration unit conversion engine."""

from __future__ import annotations

from dataclasses import dataclass

CONCENTRATION_UNIT_FACTORS: dict[str, tuple[str, float, str]] = {
    "mg/L": ("mg/L", 1.0, "aqueous"),
    "µg/L": ("mg/L", 0.001, "aqueous"),
    "mg/kg": ("mg/kg", 1.0, "solid"),
    "µg/kg": ("mg/kg", 0.001, "solid"),
    "mg/m³": ("mg/m³", 1.0, "air"),
    "µg/m³": ("mg/m³", 0.001, "air"),
}

DURATION_UNIT_DAYS: dict[str, float] = {
    "days": 1.0,
    "months": 30.4375,
    "years": 365.25,
}


@dataclass(frozen=True)
class NormalizedQuantity:
    """Preserves both original concentration/unit and normalized base value."""

    original_value: float
    original_unit: str
    normalized_value: float
    normalized_unit: str
    phase: str


@dataclass(frozen=True)
class NormalizedDuration:
    """Preserves original exposure duration and converted days/years."""

    original_value: float
    original_unit: str
    days: float
    years: float


def convert_concentration(
    value: float,
    from_unit: str,
    to_unit: str | None = None,
) -> NormalizedQuantity:
    """Convert concentration strictly within compatible physical phases."""
    if from_unit not in CONCENTRATION_UNIT_FACTORS:
        raise ValueError(f"Unsupported concentration unit: '{from_unit}'.")

    base_unit, factor, phase = CONCENTRATION_UNIT_FACTORS[from_unit]
    base_val = float(value) * factor

    if to_unit is None or to_unit == base_unit:
        return NormalizedQuantity(
            original_value=float(value),
            original_unit=from_unit,
            normalized_value=base_val,
            normalized_unit=base_unit,
            phase=phase,
        )

    if to_unit not in CONCENTRATION_UNIT_FACTORS:
        raise ValueError(f"Unsupported target concentration unit: '{to_unit}'.")

    _, target_factor, target_phase = CONCENTRATION_UNIT_FACTORS[to_unit]
    if target_phase != phase:
        raise ValueError(
            f"Incompatible unit conversion from '{from_unit}' ({phase}) to '{to_unit}' ({target_phase}). "
            "Cross-media conversions require density, moisture, or transfer parameters."
        )

    return NormalizedQuantity(
        original_value=float(value),
        original_unit=from_unit,
        normalized_value=base_val / target_factor,
        normalized_unit=to_unit,
        phase=phase,
    )


def convert_duration(duration: float, unit: str) -> NormalizedDuration:
    """Convert duration in days, months, or years into days and years."""
    clean_unit = str(unit).strip().lower()
    if clean_unit not in DURATION_UNIT_DAYS:
        raise ValueError(f"Unsupported duration unit: '{unit}'.")
    days = float(duration) * DURATION_UNIT_DAYS[clean_unit]
    years = days / 365.25
    return NormalizedDuration(
        original_value=float(duration),
        original_unit=clean_unit,
        days=days,
        years=years,
    )
