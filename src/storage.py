"""Local persistence, backup, Excel-mirroring, and cached retrieval for assessments."""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd

from src.calculator import run_assessment
from src.models import AssessmentInput, AssessmentResult
from src.reference_data import ReferenceDataManager
from src.reporting import generate_excel_bytes

DEFAULT_HISTORY_PATH = Path(__file__).resolve().parent.parent / "data" / "assessments.json"


def get_sample_demo_input() -> AssessmentInput:
    """Return the standardized illustrative demonstration case."""
    return AssessmentInput(
        contaminant_name="Lead",
        concentration=0.015,
        concentration_unit="mg/L",
        exposure_pathway="Drinking contaminated water",
        exposure_duration=1.0,
        duration_unit="years",
        affected_medium="Groundwater",
        medium_category="Groundwater",
        is_sample_demo=True,
        notes="Illustrative demonstration case only — not a verified real-world contamination incident.",
    )


def _validate_stored_record(item: object) -> bool:
    """Verify minimum structural integrity of a persisted JSON record."""
    if not isinstance(item, dict):
        return False
    required_top = {"assessment_id", "timestamp", "inputs", "indicators", "risk_level", "risk_label"}
    if not required_top.issubset(item.keys()):
        return False
    if not isinstance(item.get("inputs"), dict) or not isinstance(item.get("indicators"), dict):
        return False
    required_inputs = {
        "contaminant_name",
        "concentration",
        "concentration_unit",
        "exposure_pathway",
        "exposure_duration",
        "duration_unit",
        "affected_medium",
    }
    return required_inputs.issubset(item["inputs"].keys())


def _parse_records_from_path(path: Path) -> tuple[list[AssessmentResult], Optional[str]]:
    """Read, validate, and deduplicate stored AssessmentResult records."""
    if not path.exists():
        return [], None
    try:
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            return [], None
        raw = json.loads(content)
        if not isinstance(raw, list):
            return [], "History file root was not a JSON list."
    except (json.JSONDecodeError, OSError) as exc:
        return [], f"Corrupted history file encountered ({exc})."

    results: list[AssessmentResult] = []
    seen_ids: set[str] = set()
    skipped = 0
    for item in raw:
        if not _validate_stored_record(item):
            skipped += 1
            continue
        try:
            parsed = AssessmentResult.from_dict(item)
            if parsed.assessment_id in seen_ids:
                skipped += 1
                continue
            seen_ids.add(parsed.assessment_id)
            results.append(parsed)
        except (KeyError, TypeError, ValueError):
            skipped += 1
            continue

    results.sort(key=lambda r: r.timestamp, reverse=True)
    warn = f"Skipped {skipped} invalid or duplicate record(s) while reading local history." if skipped else None
    return results, warn


try:
    import streamlit as st

    @st.cache_data(show_spinner=False)
    def _cached_read_history(path_str: str, mtime_ns: int, size_bytes: int) -> tuple[list[dict], Optional[str]]:
        results, warn = _parse_records_from_path(Path(path_str))
        return [r.to_dict() for r in results], warn

except Exception:  # pragma: no cover - non-Streamlit environments
    _cached_read_history = None


class AssessmentStorage:
    """Manages local JSON storage, backups, Excel synchronization, and safe recovery."""

    def __init__(self, path: Optional[Path] = None, sync_excel: bool = True) -> None:
        self.path = Path(path) if path else DEFAULT_HISTORY_PATH
        self.sync_excel = sync_excel
        self.last_warning: Optional[str] = None
        self._ref_mgr: Optional[ReferenceDataManager] = None

    @property
    def backup_path(self) -> Path:
        return self.path.with_suffix(".backup.json")

    @property
    def excel_path(self) -> Path:
        return self.path.with_name(f"{self.path.stem}_history.xlsx")

    def _create_backup(self) -> None:
        """Create a safe backup copy of the existing history file prior to mutation."""
        if self.path.exists() and self.path.stat().st_size > 0:
            try:
                shutil.copy2(self.path, self.backup_path)
            except OSError:
                pass

    def _quarantine_corrupted_file(self, reason: str) -> None:
        """Back up unreadable storage file safely so new assessments can still be saved."""
        self.last_warning = reason
        try:
            if self.path.exists():
                backup = self.path.with_suffix(".corrupt.bak")
                self.path.replace(backup)
        except OSError:
            pass

    def _read_raw(self) -> list[dict]:
        self.last_warning = None
        if not self.path.exists():
            return []
        try:
            content = self.path.read_text(encoding="utf-8").strip()
            if not content:
                return []
            data = json.loads(content)
            if not isinstance(data, list):
                self._quarantine_corrupted_file("History file root was not a JSON list.")
                return []
            return data
        except (json.JSONDecodeError, OSError) as exc:
            self._quarantine_corrupted_file(f"Corrupted history file encountered ({exc}).")
            return []

    def _write_raw(self, records: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._create_backup()
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp_path.replace(self.path)
        if self.sync_excel:
            self._sync_excel_mirror(records)
        self._clear_cache()

    def _sync_excel_mirror(self, records: list[dict]) -> None:
        """Persist an atomic Excel-compatible mirror workbook alongside JSON storage."""
        parsed: list[AssessmentResult] = []
        for item in records:
            if _validate_stored_record(item):
                try:
                    parsed.append(AssessmentResult.from_dict(item))
                except (KeyError, TypeError, ValueError):
                    continue
        try:
            if self._ref_mgr is None:
                self._ref_mgr = ReferenceDataManager()
            xlsx_bytes = generate_excel_bytes(parsed, ref_mgr=self._ref_mgr)
            tmp_xlsx = self.excel_path.with_suffix(".tmp.xlsx")
            tmp_xlsx.write_bytes(xlsx_bytes)
            tmp_xlsx.replace(self.excel_path)
        except OSError:
            pass

    def _clear_cache(self) -> None:
        if _cached_read_history is not None:
            try:
                _cached_read_history.clear()
            except Exception:
                pass

    def ensure_sample_seeded(self, ref_mgr: Optional[ReferenceDataManager] = None) -> None:
        """Seed the illustrative demonstration case once on explicit request/initial setup."""
        if self.path.exists():
            return
        demo_result = run_assessment(get_sample_demo_input(), reference_manager=ref_mgr)
        self._write_raw([demo_result.to_dict()])

    def load_all(self, use_cache: bool = True) -> list[AssessmentResult]:
        """Load all saved assessments ordered newest first without recalculating."""
        self.last_warning = None
        if not self.path.exists():
            return []

        if use_cache and _cached_read_history is not None:
            try:
                stat = self.path.stat()
                dicts, warn = _cached_read_history(str(self.path), stat.st_mtime_ns, stat.st_size)
                if warn and "Corrupted" in warn:
                    # Trigger quarantine path if file is unreadable
                    self._read_raw()
                    return []
                self.last_warning = warn
                return [AssessmentResult.from_dict(d) for d in dicts]
            except Exception:
                pass

        # Fallback / non-cached path
        raw_check = self._read_raw()
        if self.last_warning:
            return []
        results, warn = _parse_records_from_path(self.path)
        self.last_warning = warn
        return results

    def load_dataframe(self) -> pd.DataFrame:
        """Return all stored assessments as a standardized Pandas DataFrame."""
        rows: list[dict] = []
        for res in self.load_all():
            inp = res.inputs
            ind = res.indicators
            rows.append(
                {
                    "assessment_id": res.assessment_id,
                    "timestamp": res.timestamp,
                    "assessment_date": res.timestamp[:10] if len(res.timestamp) >= 10 else res.timestamp,
                    "assessment_time": res.timestamp[11:19] if len(res.timestamp) >= 19 else "",
                    "contaminant_name": inp.contaminant_name,
                    "original_concentration": inp.concentration,
                    "concentration_unit": inp.concentration_unit,
                    "normalized_concentration": ind.normalized_concentration,
                    "normalized_unit": ind.normalized_unit,
                    "exposure_pathway": inp.exposure_pathway,
                    "original_exposure_duration": inp.exposure_duration,
                    "duration_unit": inp.duration_unit,
                    "normalized_exposure_duration_days": ind.exposure_duration_days,
                    "affected_medium": inp.affected_medium,
                    "hazard_quotient": ind.screening_hazard_quotient,
                    "lifetime_cancer_risk": ind.lifetime_cancer_risk,
                    "risk_level": res.risk_level,
                    "risk_label": res.risk_label,
                }
            )
        return pd.DataFrame(rows)

    def save(self, result: AssessmentResult) -> AssessmentResult:
        """Save an assessment result while preserving existing records and avoiding duplicate IDs."""
        records = self._read_raw()
        existing_ids = {r.get("assessment_id") for r in records if isinstance(r, dict)}
        while result.assessment_id in existing_ids:
            result.assessment_id = (
                f"ERA-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
            )
        records.insert(0, result.to_dict())
        self._write_raw(records)
        return result

    def get_by_id(self, assessment_id: str) -> Optional[AssessmentResult]:
        """Retrieve a single stored assessment by its ID without recalculating."""
        for result in self.load_all():
            if result.assessment_id == assessment_id:
                return result
        return None

    def delete(self, assessment_id: str) -> bool:
        """Delete a single assessment record by ID while preserving all other records."""
        records = self._read_raw()
        filtered = [r for r in records if r.get("assessment_id") != assessment_id]
        if len(filtered) == len(records):
            return False
        self._write_raw(filtered)
        return True
