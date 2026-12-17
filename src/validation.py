"""Comprehensive input sanitization, parsing, and compatibility validation."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Optional

from src.models import (
    AFFECTED_MEDIA,
    AIR_MEDIA,
    CONCENTRATION_UNITS,
    DURATION_UNITS,
    EXPOSURE_PATHWAYS,
    LEGACY_PATHWAY_ALIASES,
    PATHWAY_DESCRIPTIONS,
    SOLID_MEDIA,
    UNIT_MEDIA_HINTS,
    WATER_MEDIA,
    AssessmentInput,
)

# Allow letters, digits, spaces, and standard chemical punctuation: - ( ) , . / + '
_CONTAMINANT_PATTERN = re.compile(r"^[A-Za-z0-9\s\-\(\),./+']+$")
_MEDIUM_PATTERN = re.compile(r"^[A-Za-z0-9\s\-\(\),./']+$")
_HAS_LETTER_PATTERN = re.compile(r"[A-Za-z]")


class InputValidationError(ValueError):
    """Raised when user inputs fail completeness, numeric, or unit checks."""

    def __init__(
        self,
        message: str,
        field_errors: Optional[dict[str, str]] = None,
    ) -> None:
        super().__init__(message)
        self.field_errors: dict[str, str] = field_errors or {}


@dataclass
class ValidationResult:
    """Structured result from validating raw form or programmatic inputs."""

    is_valid: bool
    cleaned_input: Optional[AssessmentInput] = None
    field_errors: dict[str, str] = field(default_factory=dict)
    general_errors: list[str] = field(default_factory=list)


def sanitize_contaminant_name(raw_name: str) -> str:
    """Trim outer whitespace and collapse repeated internal spaces."""
    return " ".join(str(raw_name or "").split())


def validate_contaminant_name(raw_name: str) -> tuple[str, Optional[str]]:
    """Sanitize and validate a chemical/contaminant name."""
    clean_name = sanitize_contaminant_name(raw_name)
    if not clean_name:
        return "", "Contaminant name is required."
    if len(clean_name) > 100:
        return clean_name, "Contaminant name must be 100 characters or fewer."
    if not _CONTAMINANT_PATTERN.match(clean_name) or not _HAS_LETTER_PATTERN.search(clean_name):
        return (
            clean_name,
            "Enter a valid chemical/contaminant name containing letters (allowed symbols: - ( ) , . / + ').",
        )
    return clean_name, None


def parse_positive_number(
    raw_value: object,
    field_label: str,
    max_value: float = 1e12,
) -> tuple[Optional[float], Optional[str]]:
    """Parse a positive finite float from numeric or string input (supports scientific notation)."""
    if raw_value is None:
        return None, f"{field_label} is required."

    if isinstance(raw_value, bool):
        return None, f"{field_label} must be a valid number."

    if isinstance(raw_value, (int, float)):
        num = float(raw_value)
    else:
        text = str(raw_value).strip()
        if not text:
            return None, f"{field_label} is required."
        try:
            num = float(text)
        except ValueError:
            return None, (
                f"{field_label} must be a valid numerical value (decimals or scientific "
                "notation such as 0.015 or 1.5e-4 are supported)."
            )

    if not math.isfinite(num):
        return None, f"{field_label} must be a finite number."
    if num < 0:
        return None, f"{field_label} cannot be negative."
    if num == 0:
        return None, f"{field_label} must be greater than zero."
    if num > max_value:
        return None, f"{field_label} exceeds the maximum supported screening bound ({max_value:g})."
    return num, None


def validate_pathway_medium_compatibility(
    pathway: str,
    medium: str,
    is_custom_medium: bool = False,
) -> Optional[str]:
    """Ensure the selected exposure pathway is scientifically compatible with the medium."""
    if is_custom_medium or medium == "Other":
        return None

    allowed_media_by_pathway: dict[str, set[str]] = {
        "Drinking contaminated water": WATER_MEDIA,
        "Ingestion": WATER_MEDIA | SOLID_MEDIA,
        "Consumption of contaminated food": {"Food"},
        "Inhalation": AIR_MEDIA,
        "Dermal contact": WATER_MEDIA | {"Soil"},
    }
    allowed = allowed_media_by_pathway.get(pathway)
    if allowed is None:
        return f"Unsupported exposure pathway '{pathway}'."

    if medium not in allowed:
        expected = ", ".join(sorted(allowed))
        return (
            f"Incompatible pathway and medium: '{pathway}' cannot be evaluated directly for "
            f"'{medium}' without phase-transfer parameters. Compatible media: {expected} (or 'Other')."
        )
    return None


def validate_unit_medium_compatibility(
    unit: str,
    medium: str,
    is_custom_medium: bool = False,
) -> Optional[str]:
    """Ensure concentration units match the physical phase of the affected medium."""
    if is_custom_medium or medium == "Other":
        return None

    allowed_media = UNIT_MEDIA_HINTS.get(unit, set())
    if medium not in allowed_media:
        if medium in WATER_MEDIA:
            expected = "mg/L or µg/L"
        elif medium in SOLID_MEDIA:
            expected = "mg/kg or µg/kg"
        elif medium in AIR_MEDIA:
            expected = "mg/m³ or µg/m³"
        else:
            expected = "a phase-appropriate unit"
        return (
            f"Measurement unit '{unit}' is incompatible with '{medium}'. "
            f"Cross-media conversion requires site-specific density/moisture parameters. "
            f"Please select {expected}."
        )
    return None


def validate_raw_form_inputs(
    contaminant_name: str,
    concentration_raw: object,
    concentration_unit: Optional[str],
    exposure_pathway: Optional[str],
    exposure_duration_raw: object,
    duration_unit: Optional[str],
    affected_medium_choice: Optional[str],
    custom_medium_raw: str = "",
    is_sample_demo: bool = False,
    notes: str = "",
) -> ValidationResult:
    """Validate all form inputs and return field-level errors or a clean AssessmentInput."""
    field_errors: dict[str, str] = {}
    general_errors: list[str] = []

    # 1. Contaminant name
    clean_name, name_err = validate_contaminant_name(contaminant_name)
    if name_err:
        field_errors["contaminant_name"] = name_err

    # 2. Concentration & unit
    conc_val, conc_err = parse_positive_number(concentration_raw, "Concentration", max_value=1e12)
    if conc_err:
        field_errors["concentration"] = conc_err

    if not concentration_unit or concentration_unit not in CONCENTRATION_UNITS:
        field_errors["concentration_unit"] = (
            f"Select a valid concentration unit ({', '.join(CONCENTRATION_UNITS)})."
        )

    # 3. Exposure pathway (normalize legacy label if passed programmatically)
    canonical_pathway = LEGACY_PATHWAY_ALIASES.get(str(exposure_pathway or ""), str(exposure_pathway or ""))
    if not canonical_pathway or canonical_pathway not in EXPOSURE_PATHWAYS:
        field_errors["exposure_pathway"] = "Select a valid exposure pathway."

    # 4. Exposure duration & unit
    dur_val, dur_err = parse_positive_number(exposure_duration_raw, "Exposure duration", max_value=1e6)
    if dur_err:
        field_errors["exposure_duration"] = dur_err

    clean_dur_unit = str(duration_unit or "").strip().lower()
    if clean_dur_unit not in DURATION_UNITS:
        field_errors["duration_unit"] = f"Select a valid duration unit ({', '.join(DURATION_UNITS)})."

    # 5. Affected medium & custom "Other" handling
    is_custom_medium = False
    resolved_medium = str(affected_medium_choice or "").strip()
    clean_custom_medium = sanitize_contaminant_name(custom_medium_raw)

    if not resolved_medium:
        field_errors["affected_medium"] = "Select an affected environmental medium."
    elif resolved_medium == "Other":
        is_custom_medium = True
        if not clean_custom_medium:
            field_errors["custom_medium"] = "Please specify the affected medium when 'Other' is selected."
        elif len(clean_custom_medium) > 80:
            field_errors["custom_medium"] = "Custom medium name must be 80 characters or fewer."
        elif not _MEDIUM_PATTERN.match(clean_custom_medium) or not _HAS_LETTER_PATTERN.search(clean_custom_medium):
            field_errors["custom_medium"] = "Enter a valid medium name containing letters."
        else:
            resolved_medium = clean_custom_medium
    elif resolved_medium not in AFFECTED_MEDIA:
        # Programmatic custom medium passed directly
        is_custom_medium = True
        if not _MEDIUM_PATTERN.match(resolved_medium) or not _HAS_LETTER_PATTERN.search(resolved_medium):
            field_errors["affected_medium"] = f"Unsupported affected medium '{resolved_medium}'."

    # Cross-field compatibility checks (only if individual fields are valid)
    if (
        "concentration_unit" not in field_errors
        and "affected_medium" not in field_errors
        and "custom_medium" not in field_errors
        and concentration_unit
    ):
        unit_err = validate_unit_medium_compatibility(
            concentration_unit, resolved_medium, is_custom_medium=is_custom_medium
        )
        if unit_err:
            field_errors["concentration_unit"] = unit_err
            general_errors.append(unit_err)

    if (
        "exposure_pathway" not in field_errors
        and "affected_medium" not in field_errors
        and "custom_medium" not in field_errors
    ):
        pw_err = validate_pathway_medium_compatibility(
            canonical_pathway, resolved_medium, is_custom_medium=is_custom_medium
        )
        if pw_err:
            field_errors["exposure_pathway"] = pw_err
            general_errors.append(pw_err)

    if field_errors or general_errors:
        return ValidationResult(
            is_valid=False,
            cleaned_input=None,
            field_errors=field_errors,
            general_errors=general_errors,
        )

    assert conc_val is not None and dur_val is not None and concentration_unit is not None
    cleaned = AssessmentInput(
        contaminant_name=clean_name,
        concentration=conc_val,
        concentration_unit=concentration_unit,
        exposure_pathway=canonical_pathway,
        exposure_duration=dur_val,
        duration_unit=clean_dur_unit,
        affected_medium=resolved_medium,
        medium_category="Other" if is_custom_medium else resolved_medium,
        is_sample_demo=is_sample_demo,
        notes=notes.strip(),
    )
    return ValidationResult(is_valid=True, cleaned_input=cleaned)


def get_pathway_explanation(pathway: str) -> str:
    """Return a concise user-facing explanation for a selectable exposure pathway."""
    canonical = LEGACY_PATHWAY_ALIASES.get(pathway, pathway)
    return PATHWAY_DESCRIPTIONS.get(canonical, "")
