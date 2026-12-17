"""Compatibility adapter wrapping risk_engine.toxicity_database.ToxicityReferenceDatabase."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from risk_engine.toxicity_database import (
    DEFAULT_TOXICITY_DB_PATH as DEFAULT_REFERENCE_PATH,
    DEFAULT_TOXICITY_PROFILES as DEFAULT_REFERENCE_CONTAMINANTS,
    ToxicityReferenceDatabase,
)


class ReferenceDataManager(ToxicityReferenceDatabase):
    """Backward-compatible manager delegating to ToxicityReferenceDatabase."""

    def __init__(self, path: Optional[Path] = None) -> None:
        super().__init__(path=path or DEFAULT_REFERENCE_PATH)

    def lookup(self, contaminant_name: str) -> Optional[dict[str, Any]]:
        return self.lookup_raw(contaminant_name)


__all__ = [
    "DEFAULT_REFERENCE_CONTAMINANTS",
    "DEFAULT_REFERENCE_PATH",
    "ReferenceDataManager",
]
