"""Traceable, configurable scientific toxicity and screening reference database.

Every toxicity value includes explicit reference organization, source document,
publication/revision year, exposure route, unit, and critical toxicological
endpoint. No toxicity values are fabricated for contaminants lacking validated
reference parameters (e.g., Lead has no established RfD or CSF).
"""

from __future__ import annotations

import copy
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

DEFAULT_TOXICITY_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "reference_values.json"


@dataclass
class ToxicityReference:
    """Single traceable toxicity or environmental benchmark value."""

    parameter_type: str  # "RfD", "RfC", "CSF", "IUR", "Benchmark"
    value: float
    unit: str
    exposure_pathway: str  # "oral", "inhalation", "dermal", "medium_benchmark"
    affected_medium: str   # "water", "soil", "food", "air", "any"
    organization: str
    source_document: str
    publication_year: str
    target_endpoint: str = "General systemic toxicity"
    notes: str = ""

    def citation(self) -> str:
        return f"{self.organization}, {self.source_document} ({self.publication_year})"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ToxicityReference":
        return cls(
            parameter_type=str(data["parameter_type"]),
            value=float(data["value"]),
            unit=str(data["unit"]),
            exposure_pathway=str(data["exposure_pathway"]),
            affected_medium=str(data.get("affected_medium", "any")),
            organization=str(data["organization"]),
            source_document=str(data["source_document"]),
            publication_year=str(data["publication_year"]),
            target_endpoint=str(data.get("target_endpoint", "General systemic toxicity")),
            notes=str(data.get("notes", "")),
        )


@dataclass
class ContaminantToxicityProfile:
    """Full reference profile for one contaminant across routes and media."""

    display_name: str
    aliases: list[str] = field(default_factory=list)
    chemical_class: str = "Configured Contaminant"
    notes: str = ""
    references: list[ToxicityReference] = field(default_factory=list)
    # Optional documented dermal absorption/permeability constants (RAGS Part E)
    dermal_abs_soil: Optional[float] = None
    dermal_abs_source: str = ""
    dermal_kp_water_cm_hr: Optional[float] = None
    dermal_kp_source: str = ""
    giabs: Optional[float] = None
    giabs_source: str = ""


def _build_default_profiles() -> dict[str, dict[str, Any]]:
    """Construct scientifically traceable default reference entries."""
    return {
        "lead": {
            "display_name": "Lead",
            "aliases": ["pb", "lead (pb)", "plumbum"],
            "chemical_class": "Heavy Metal",
            "notes": (
                "US EPA IRIS does not establish a threshold Reference Dose (RfD) or Cancer Slope Factor "
                "for Lead because adverse neurodevelopmental effects occur without an identified safe "
                "threshold (MCLG = 0). Quantitative risk evaluation requires blood-lead biokinetic modeling "
                "(e.g., IEUBK / Adult Lead Methodology)."
            ),
            "media_guidelines": {
                "water": {
                    "value": 0.010,
                    "unit": "mg/L",
                    "source": "WHO Guidelines for Drinking-water Quality, 4th ed. (2022); US EPA Action Level = 0.015 mg/L",
                    "organization": "WHO / US EPA",
                    "source_document": "WHO Guidelines for Drinking-water Quality (4th ed.); US EPA Lead & Copper Rule",
                    "publication_year": "2022",
                },
                "soil": {
                    "value": 200.0,
                    "unit": "mg/kg",
                    "source": "US EPA Updated Residential Soil Lead Guidance (2024)",
                    "organization": "US EPA",
                    "source_document": "Updated Residential Soil Lead Guidance for CERCLA Sites and RCRA Corrective Action Facilities",
                    "publication_year": "2024",
                },
                "air": {
                    "value": 0.0005,
                    "unit": "mg/m³",
                    "source": "WHO Air Quality Guidelines for Europe, 2nd ed. (2000)",
                    "organization": "WHO",
                    "source_document": "Air Quality Guidelines for Europe (2nd ed.)",
                    "publication_year": "2000",
                },
            },
            "toxicity": {
                "oral_rfd": None,
                "oral_rfd_food": None,
                "inhalation_rfc": None,
                "oral_csf": None,
                "inhalation_iur": None,
                "dermal_abs_soil": None,
                "dermal_kp_water_cm_hr": None,
                "giabs": None,
                "toxicity_note": (
                    "No RfD or CSF is established for Lead; conventional HQ/Cancer Risk calculations "
                    "are not scientifically appropriate."
                ),
            },
        },
        "arsenic": {
            "display_name": "Arsenic",
            "aliases": ["as", "inorganic arsenic", "arsenic (as)"],
            "chemical_class": "Metalloid",
            "notes": "Inorganic arsenic reference parameters from US EPA IRIS and WHO.",
            "media_guidelines": {
                "water": {
                    "value": 0.010,
                    "unit": "mg/L",
                    "source": "WHO Drinking-water Quality Guideline (2022) & US EPA Arsenic Rule MCL (2001)",
                    "organization": "WHO / US EPA",
                    "source_document": "WHO Guidelines for Drinking-water Quality; US EPA 40 CFR 141.62",
                    "publication_year": "2022",
                },
                "soil": {
                    "value": 22.0,
                    "unit": "mg/kg",
                    "source": "US EPA Regional Screening Level (non-cancer residential soil, 2024)",
                    "organization": "US EPA",
                    "source_document": "Regional Screening Levels (RSLs) Generic Tables",
                    "publication_year": "2024",
                },
                "food": {
                    "value": 0.2,
                    "unit": "mg/kg",
                    "source": "Codex Alimentarius CXS 193-1995 (polished rice inorganic arsenic ML, 2019)",
                    "organization": "FAO/WHO Codex",
                    "source_document": "General Standard for Contaminants and Toxins in Food and Feed (CXS 193-1995)",
                    "publication_year": "2019",
                },
            },
            "toxicity": {
                "oral_rfd": {
                    "value": 0.0003,
                    "unit": "mg/kg-day",
                    "source": "US EPA IRIS Summary for Arsenic, inorganic (1991/1993)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Arsenic, inorganic (CASRN 7440-38-2)",
                    "publication_year": "1993",
                    "target_endpoint": "Dermal (hyperpigmentation, keratosis) & vascular",
                },
                "inhalation_rfc": None,
                "oral_csf": {
                    "value": 1.5,
                    "unit": "(mg/kg-day)^-1",
                    "source": "US EPA IRIS Oral Slope Factor for Arsenic, inorganic (1995)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Arsenic, inorganic",
                    "publication_year": "1995",
                    "target_endpoint": "Skin cancer",
                },
                "inhalation_iur": {
                    "value": 0.0043,
                    "unit": "(µg/m³)^-1",
                    "source": "US EPA IRIS Inhalation Unit Risk (1995)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Arsenic, inorganic",
                    "publication_year": "1995",
                    "target_endpoint": "Lung cancer",
                },
                "dermal_abs_soil": 0.03,
                "dermal_abs_source": "US EPA RAGS Part E, Exhibit 3-4 (2004)",
                "dermal_kp_water_cm_hr": 0.001,
                "dermal_kp_source": "US EPA RAGS Part E, Exhibit B-4 (2004)",
                "giabs": 1.0,
                "giabs_source": "US EPA RAGS Part E, Exhibit 4-1 (2004)",
                "toxicity_note": "Both non-cancer RfD and oral/inhalation carcinogenic slope values are documented.",
            },
        },
        "mercury": {
            "display_name": "Mercury",
            "aliases": ["hg", "inorganic mercury", "mercury (hg)"],
            "chemical_class": "Heavy Metal",
            "notes": (
                "Speciation governs toxicity: water/soil use inorganic mercuric chloride RfD; "
                "food (fish/seafood) uses methylmercury RfD; air uses elemental mercury vapor RfC."
            ),
            "media_guidelines": {
                "water": {
                    "value": 0.006,
                    "unit": "mg/L",
                    "source": "WHO Drinking-water Quality Guideline (inorganic Hg, 2022; US EPA MCL = 0.002 mg/L)",
                    "organization": "WHO",
                    "source_document": "WHO Guidelines for Drinking-water Quality (4th ed.)",
                    "publication_year": "2022",
                },
                "soil": {
                    "value": 23.0,
                    "unit": "mg/kg",
                    "source": "US EPA Regional Screening Level (residential soil, mercuric chloride)",
                    "organization": "US EPA",
                    "source_document": "Regional Screening Levels (RSLs) Generic Tables",
                    "publication_year": "2024",
                },
                "air": {
                    "value": 0.0003,
                    "unit": "mg/m³",
                    "source": "US EPA IRIS RfC for Elemental Mercury (1995)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Mercury, elemental (CASRN 7439-97-6)",
                    "publication_year": "1995",
                },
                "food": {
                    "value": 0.5,
                    "unit": "mg/kg",
                    "source": "Codex Alimentarius CXS 193-1995 (methylmercury in fish)",
                    "organization": "FAO/WHO Codex",
                    "source_document": "General Standard for Contaminants and Toxins in Food and Feed (CXS 193-1995)",
                    "publication_year": "2019",
                },
            },
            "toxicity": {
                "oral_rfd": {
                    "value": 0.0003,
                    "unit": "mg/kg-day",
                    "source": "US EPA IRIS Oral RfD for Mercuric Chloride (1995)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Mercuric chloride (CASRN 7487-94-7)",
                    "publication_year": "1995",
                    "target_endpoint": "Renal / Autoimmune glomerulonephritis",
                },
                "oral_rfd_food": {
                    "value": 0.0001,
                    "unit": "mg/kg-day",
                    "source": "US EPA IRIS Oral RfD for Methylmercury (2001)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Methylmercury (CASRN 22967-92-6)",
                    "publication_year": "2001",
                    "target_endpoint": "Developmental neurotoxicity",
                },
                "inhalation_rfc": {
                    "value": 0.0003,
                    "unit": "mg/m³",
                    "source": "US EPA IRIS Inhalation RfC for Elemental Mercury (1995)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Mercury, elemental",
                    "publication_year": "1995",
                    "target_endpoint": "Central nervous system (tremor / neurobehavioral)",
                },
                "oral_csf": None,
                "inhalation_iur": None,
                "dermal_abs_soil": None,
                "dermal_kp_water_cm_hr": None,
                "giabs": None,
                "toxicity_note": "Dermal absorption parameters are omitted for inorganic/elemental mercury screening.",
            },
        },
        "benzene": {
            "display_name": "Benzene",
            "aliases": ["c6h6"],
            "chemical_class": "Volatile Organic Compound (VOC)",
            "notes": "Known human carcinogen (US EPA Group A) with both non-cancer and cancer benchmarks.",
            "media_guidelines": {
                "water": {
                    "value": 0.005,
                    "unit": "mg/L",
                    "source": "US EPA National Primary Drinking Water Regulation MCL (40 CFR 141.61)",
                    "organization": "US EPA",
                    "source_document": "National Primary Drinking Water Regulations",
                    "publication_year": "2009",
                },
                "soil": {
                    "value": 1.2,
                    "unit": "mg/kg",
                    "source": "US EPA Regional Screening Level (residential soil, 2024)",
                    "organization": "US EPA",
                    "source_document": "Regional Screening Levels (RSLs) Generic Tables",
                    "publication_year": "2024",
                },
                "air": {
                    "value": 0.03,
                    "unit": "mg/m³",
                    "source": "US EPA IRIS Inhalation RfC (2003)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Benzene (CASRN 71-43-2)",
                    "publication_year": "2003",
                },
            },
            "toxicity": {
                "oral_rfd": {
                    "value": 0.004,
                    "unit": "mg/kg-day",
                    "source": "US EPA IRIS Oral RfD (2003)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Benzene",
                    "publication_year": "2003",
                    "target_endpoint": "Hematological (decreased lymphocyte count)",
                },
                "inhalation_rfc": {
                    "value": 0.03,
                    "unit": "mg/m³",
                    "source": "US EPA IRIS Inhalation RfC (2003)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Benzene",
                    "publication_year": "2003",
                    "target_endpoint": "Hematological (decreased lymphocyte count)",
                },
                "oral_csf": {
                    "value": 0.055,
                    "unit": "(mg/kg-day)^-1",
                    "source": "US EPA IRIS Oral Slope Factor (upper-bound, 2000)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Benzene",
                    "publication_year": "2000",
                    "target_endpoint": "Leukemia",
                },
                "inhalation_iur": {
                    "value": 0.0000078,
                    "unit": "(µg/m³)^-1",
                    "source": "US EPA IRIS Inhalation Unit Risk (upper-bound 7.8E-6, 2000)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Benzene",
                    "publication_year": "2000",
                    "target_endpoint": "Leukemia",
                },
                "dermal_abs_soil": None,
                "dermal_kp_water_cm_hr": 0.015,
                "dermal_kp_source": "US EPA RAGS Part E, Exhibit B-3 (2004)",
                "giabs": 1.0,
                "giabs_source": "US EPA RAGS Part E, Exhibit 4-1 (2004)",
                "toxicity_note": "For soil dermal contact, RAGS Part E notes VOCs volatilize rapidly and default ABSd is not assigned.",
            },
        },
        "cadmium": {
            "display_name": "Cadmium",
            "aliases": ["cd", "cadmium (cd)"],
            "chemical_class": "Heavy Metal",
            "notes": "Water vs. dietary oral RfDs differ due to bioavailability; ATSDR provides chronic inhalation MRL.",
            "media_guidelines": {
                "water": {
                    "value": 0.003,
                    "unit": "mg/L",
                    "source": "WHO Drinking-water Quality Guideline (2022; US EPA MCL = 0.005 mg/L)",
                    "organization": "WHO",
                    "source_document": "WHO Guidelines for Drinking-water Quality (4th ed.)",
                    "publication_year": "2022",
                },
                "soil": {
                    "value": 7.1,
                    "unit": "mg/kg",
                    "source": "US EPA Regional Screening Level (non-cancer residential soil, 2024)",
                    "organization": "US EPA",
                    "source_document": "Regional Screening Levels (RSLs) Generic Tables",
                    "publication_year": "2024",
                },
                "food": {
                    "value": 0.1,
                    "unit": "mg/kg",
                    "source": "Codex Alimentarius CXS 193-1995 (illustrative cereal/vegetable range)",
                    "organization": "FAO/WHO Codex",
                    "source_document": "General Standard for Contaminants and Toxins in Food and Feed (CXS 193-1995)",
                    "publication_year": "2019",
                },
                "air": {
                    "value": 0.000005,
                    "unit": "mg/m³",
                    "source": "WHO Air Quality Guidelines for Europe (5 ng/m³, 2000)",
                    "organization": "WHO",
                    "source_document": "Air Quality Guidelines for Europe (2nd ed.)",
                    "publication_year": "2000",
                },
            },
            "toxicity": {
                "oral_rfd": {
                    "value": 0.0005,
                    "unit": "mg/kg-day",
                    "source": "US EPA IRIS Oral RfD — Water (1989)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Cadmium (CASRN 7440-43-9)",
                    "publication_year": "1989",
                    "target_endpoint": "Renal (significant proteinuria)",
                },
                "oral_rfd_food": {
                    "value": 0.001,
                    "unit": "mg/kg-day",
                    "source": "US EPA IRIS Oral RfD — Food (1989)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Cadmium (CASRN 7440-43-9)",
                    "publication_year": "1989",
                    "target_endpoint": "Renal (significant proteinuria)",
                },
                "inhalation_rfc": {
                    "value": 0.00001,
                    "unit": "mg/m³",
                    "source": "ATSDR Chronic Inhalation MRL (0.01 µg/m³, 2012)",
                    "organization": "ATSDR",
                    "source_document": "Toxicological Profile for Cadmium",
                    "publication_year": "2012",
                    "target_endpoint": "Renal / Respiratory",
                },
                "oral_csf": None,
                "inhalation_iur": {
                    "value": 0.0018,
                    "unit": "(µg/m³)^-1",
                    "source": "US EPA IRIS Inhalation Unit Risk (1.8E-3, 1987)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Cadmium",
                    "publication_year": "1987",
                    "target_endpoint": "Respiratory tract cancer",
                },
                "dermal_abs_soil": 0.001,
                "dermal_abs_source": "US EPA RAGS Part E, Exhibit 3-4 (2004)",
                "dermal_kp_water_cm_hr": 0.001,
                "dermal_kp_source": "US EPA RAGS Part E, Exhibit B-4 (2004)",
                "giabs": 0.05,
                "giabs_source": "US EPA RAGS Part E, Exhibit 4-1 (water GIABS = 0.05, 2004)",
                "toxicity_note": "Oral RfD differentiates water (0.0005) and food (0.001 mg/kg-day).",
            },
        },
        "chromium (vi)": {
            "display_name": "Chromium (VI)",
            "aliases": ["cr(vi)", "hexavalent chromium", "chromium 6", "chromium"],
            "chemical_class": "Heavy Metal",
            "notes": "Hexavalent chromium toxicity benchmarks (US EPA IRIS).",
            "media_guidelines": {
                "water": {
                    "value": 0.05,
                    "unit": "mg/L",
                    "source": "WHO Provisional Drinking-water Guideline (total chromium, 2022)",
                    "organization": "WHO",
                    "source_document": "WHO Guidelines for Drinking-water Quality (4th ed.)",
                    "publication_year": "2022",
                },
                "soil": {
                    "value": 0.3,
                    "unit": "mg/kg",
                    "source": "US EPA Regional Screening Level (residential soil, Cr(VI), 2024)",
                    "organization": "US EPA",
                    "source_document": "Regional Screening Levels (RSLs) Generic Tables",
                    "publication_year": "2024",
                },
                "air": {
                    "value": 0.0001,
                    "unit": "mg/m³",
                    "source": "US EPA IRIS Inhalation RfC (Cr(VI) particulates, 1998)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Chromium (VI) (CASRN 18540-29-9)",
                    "publication_year": "1998",
                },
            },
            "toxicity": {
                "oral_rfd": {
                    "value": 0.003,
                    "unit": "mg/kg-day",
                    "source": "US EPA IRIS Oral RfD (1998)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Chromium (VI)",
                    "publication_year": "1998",
                    "target_endpoint": "No adverse effect observed in chronic rat study (systemic)",
                },
                "inhalation_rfc": {
                    "value": 0.0001,
                    "unit": "mg/m³",
                    "source": "US EPA IRIS Inhalation RfC (particulates, 1998)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Chromium (VI)",
                    "publication_year": "1998",
                    "target_endpoint": "Respiratory (nasal septum atrophy / lactate dehydrogenase)",
                },
                "oral_csf": None,
                "inhalation_iur": {
                    "value": 0.012,
                    "unit": "(µg/m³)^-1",
                    "source": "US EPA IRIS Inhalation Unit Risk (1.2E-2, 1998)",
                    "organization": "US EPA",
                    "source_document": "IRIS Chemical Assessment Summary: Chromium (VI)",
                    "publication_year": "1998",
                    "target_endpoint": "Lung cancer",
                },
                "dermal_abs_soil": None,
                "dermal_kp_water_cm_hr": 0.002,
                "dermal_kp_source": "US EPA RAGS Part E, Exhibit B-4 (2004)",
                "giabs": 0.025,
                "giabs_source": "US EPA RAGS Part E, Exhibit 4-1 (2004)",
                "toxicity_note": "Valence-specific analysis is essential (Cr(III) vs Cr(VI)).",
            },
        },
    }


DEFAULT_TOXICITY_PROFILES = _build_default_profiles()


class ToxicityReferenceDatabase:
    """Loads, queries, updates, and persists traceable toxicity reference data."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else DEFAULT_TOXICITY_DB_PATH
        self._data: dict[str, dict[str, Any]] = {}
        self.load()

    def load(self) -> dict[str, dict[str, Any]]:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and raw:
                    self._data = raw
                    return self._data
            except (json.JSONDecodeError, OSError):
                pass
        self._data = copy.deepcopy(DEFAULT_TOXICITY_PROFILES)
        self.save()
        return self._data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")

    def reset_defaults(self) -> None:
        self._data = copy.deepcopy(DEFAULT_TOXICITY_PROFILES)
        self.save()

    def list_all(self) -> dict[str, dict[str, Any]]:
        return copy.deepcopy(self._data)

    def lookup_raw(self, contaminant_name: str) -> Optional[dict[str, Any]]:
        query = contaminant_name.strip().lower()
        if not query:
            return None
        if query in self._data:
            return copy.deepcopy(self._data[query])
        for entry in self._data.values():
            if entry.get("display_name", "").strip().lower() == query:
                return copy.deepcopy(entry)
            aliases = [str(a).strip().lower() for a in entry.get("aliases", [])]
            if query in aliases:
                return copy.deepcopy(entry)
        return None

    def get_medium_benchmark(self, entry: dict[str, Any], medium_category: Optional[str]) -> Optional[ToxicityReference]:
        if not entry or not medium_category:
            return None
        g = entry.get("media_guidelines", {}).get(medium_category)
        if not g:
            return None
        return ToxicityReference(
            parameter_type="Benchmark",
            value=float(g["value"]),
            unit=str(g["unit"]),
            exposure_pathway="medium_benchmark",
            affected_medium=medium_category,
            organization=str(g.get("organization", "Reference Organization")),
            source_document=str(g.get("source_document") or g.get("source", "Reference Library")),
            publication_year=str(g.get("publication_year", "N/A")),
            target_endpoint="Media screening benchmark",
            notes=str(g.get("source", "")),
        )

    def get_route_toxicity_references(
        self,
        entry: dict[str, Any],
        pathway: str,
        medium_category: Optional[str],
    ) -> dict[str, Any]:
        """Select pathway- and medium-appropriate RfD/RfC, CSF/IUR, and dermal factors."""
        tox = entry.get("toxicity", {}) if entry else {}
        out: dict[str, Any] = {
            "noncancer_ref": None,
            "cancer_ref": None,
            "dermal_abs_soil": tox.get("dermal_abs_soil"),
            "dermal_abs_source": tox.get("dermal_abs_source", ""),
            "dermal_kp_water_cm_hr": tox.get("dermal_kp_water_cm_hr"),
            "dermal_kp_source": tox.get("dermal_kp_source", ""),
            "giabs": tox.get("giabs"),
            "giabs_source": tox.get("giabs_source", ""),
            "toxicity_note": tox.get("toxicity_note", ""),
        }

        def _make_ref(info: Optional[dict[str, Any]], param_type: str, route: str, med: str) -> Optional[ToxicityReference]:
            if not info or info.get("value") is None:
                return None
            return ToxicityReference(
                parameter_type=param_type,
                value=float(info["value"]),
                unit=str(info["unit"]),
                exposure_pathway=route,
                affected_medium=med,
                organization=str(info.get("organization", "Reference Organization")),
                source_document=str(info.get("source_document") or info.get("source", "Reference Library")),
                publication_year=str(info.get("publication_year", "N/A")),
                target_endpoint=str(info.get("target_endpoint", "General systemic toxicity")),
                notes=str(info.get("source", "")),
            )

        if pathway == "Inhalation":
            out["noncancer_ref"] = _make_ref(tox.get("inhalation_rfc"), "RfC", "inhalation", "air")
            out["cancer_ref"] = _make_ref(tox.get("inhalation_iur"), "IUR", "inhalation", "air")
        elif pathway in {"Drinking contaminated water", "Ingestion", "Consumption of contaminated food"}:
            # Prefer food-specific RfD when medium is Food and one exists (e.g., Methylmercury, Cadmium)
            rfd_info = tox.get("oral_rfd_food") if medium_category == "food" and tox.get("oral_rfd_food") else tox.get("oral_rfd")
            out["noncancer_ref"] = _make_ref(rfd_info, "RfD", "oral", medium_category or "any")
            out["cancer_ref"] = _make_ref(tox.get("oral_csf"), "CSF", "oral", medium_category or "any")
        elif pathway == "Dermal contact":
            # US EPA RAGS Part E: Dermal RfD_abs = RfD_oral * GIABS; CSF_dermal = CSF_oral / GIABS
            oral_rfd = _make_ref(tox.get("oral_rfd"), "RfD", "oral", medium_category or "any")
            giabs = tox.get("giabs")
            if oral_rfd is not None and giabs is not None and float(giabs) > 0:
                out["noncancer_ref"] = ToxicityReference(
                    parameter_type="RfD_dermal",
                    value=oral_rfd.value * float(giabs),
                    unit="mg/kg-day",
                    exposure_pathway="dermal",
                    affected_medium=medium_category or "any",
                    organization=oral_rfd.organization,
                    source_document=f"{oral_rfd.source_document} adjusted by GIABS={giabs} ({tox.get('giabs_source', 'EPA RAGS Part E')})",
                    publication_year=oral_rfd.publication_year,
                    target_endpoint=oral_rfd.target_endpoint,
                    notes=f"Oral RfD ({oral_rfd.value:g}) x GIABS ({giabs})",
                )
            oral_csf = _make_ref(tox.get("oral_csf"), "CSF", "oral", medium_category or "any")
            if oral_csf is not None and giabs is not None and float(giabs) > 0:
                out["cancer_ref"] = ToxicityReference(
                    parameter_type="CSF_dermal",
                    value=oral_csf.value / float(giabs),
                    unit="(mg/kg-day)^-1",
                    exposure_pathway="dermal",
                    affected_medium=medium_category or "any",
                    organization=oral_csf.organization,
                    source_document=f"{oral_csf.source_document} adjusted by GIABS={giabs} ({tox.get('giabs_source', 'EPA RAGS Part E')})",
                    publication_year=oral_csf.publication_year,
                    target_endpoint=oral_csf.target_endpoint,
                    notes=f"Oral CSF ({oral_csf.value:g}) / GIABS ({giabs})",
                )

        return out

    def upsert_contaminant(
        self,
        name: str,
        chemical_class: str,
        notes: str,
        water_guideline: Optional[float] = None,
        water_source: str = "User-configured reference",
        soil_guideline: Optional[float] = None,
        soil_source: str = "User-configured reference",
        air_guideline: Optional[float] = None,
        air_source: str = "User-configured reference",
        food_guideline: Optional[float] = None,
        food_source: str = "User-configured reference",
        oral_rfd: Optional[float] = None,
        oral_rfd_source: str = "User-configured reference",
        inhalation_rfc: Optional[float] = None,
        inhalation_rfc_source: str = "User-configured reference",
        oral_csf: Optional[float] = None,
        oral_csf_source: str = "User-configured reference",
        inhalation_iur: Optional[float] = None,
        inhalation_iur_source: str = "User-configured reference",
        organization: str = "User-Configured",
        publication_year: str = "Custom",
        target_endpoint: str = "User-configured endpoint",
    ) -> str:
        """Add or update a contaminant entry while preserving existing aliases/metadata."""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Contaminant name cannot be empty.")

        existing = self.lookup_raw(clean_name)
        key = clean_name.lower()
        preserved_aliases = list(existing.get("aliases", [])) if existing else []

        media_guidelines: dict[str, dict[str, Any]] = {}
        for med, val, unit, src in [
            ("water", water_guideline, "mg/L", water_source),
            ("soil", soil_guideline, "mg/kg", soil_source),
            ("air", air_guideline, "mg/m³", air_source),
            ("food", food_guideline, "mg/kg", food_source),
        ]:
            if val is not None and val > 0:
                media_guidelines[med] = {
                    "value": float(val),
                    "unit": unit,
                    "source": src.strip() or "User-configured reference",
                    "organization": organization.strip() or "User-Configured",
                    "source_document": src.strip() or "User-configured reference",
                    "publication_year": publication_year.strip() or "Custom",
                }

        def _tox_obj(val: Optional[float], unit: str, src: str) -> Optional[dict[str, Any]]:
            if val is None or val <= 0:
                return None
            return {
                "value": float(val),
                "unit": unit,
                "source": src.strip() or "User-configured reference",
                "organization": organization.strip() or "User-Configured",
                "source_document": src.strip() or "User-configured reference",
                "publication_year": publication_year.strip() or "Custom",
                "target_endpoint": target_endpoint.strip() or "User-configured endpoint",
            }

        prev_tox = existing.get("toxicity", {}) if existing else {}
        toxicity: dict[str, Any] = {
            "oral_rfd": _tox_obj(oral_rfd, "mg/kg-day", oral_rfd_source),
            "inhalation_rfc": _tox_obj(inhalation_rfc, "mg/m³", inhalation_rfc_source),
            "oral_csf": _tox_obj(oral_csf, "(mg/kg-day)^-1", oral_csf_source),
            "inhalation_iur": _tox_obj(inhalation_iur, "(µg/m³)^-1", inhalation_iur_source),
            "dermal_abs_soil": prev_tox.get("dermal_abs_soil"),
            "dermal_abs_source": prev_tox.get("dermal_abs_source", ""),
            "dermal_kp_water_cm_hr": prev_tox.get("dermal_kp_water_cm_hr"),
            "dermal_kp_source": prev_tox.get("dermal_kp_source", ""),
            "giabs": prev_tox.get("giabs"),
            "giabs_source": prev_tox.get("giabs_source", ""),
            "toxicity_note": notes.strip() or "Custom configured screening entry.",
        }

        self._data[key] = {
            "display_name": clean_name,
            "aliases": preserved_aliases,
            "chemical_class": chemical_class.strip() or "Custom Entry",
            "notes": notes.strip() or "User-configured screening entry.",
            "media_guidelines": media_guidelines,
            "toxicity": toxicity,
        }
        self.save()
        return key

    def delete_custom(self, contaminant_name: str) -> bool:
        """Delete a contaminant entry (if present)."""
        key = contaminant_name.strip().lower()
        if key in self._data:
            del self._data[key]
            self.save()
            return True
        return False
