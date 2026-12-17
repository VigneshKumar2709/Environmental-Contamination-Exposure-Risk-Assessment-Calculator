# Project Overview — Environmental Contamination Exposure & Risk Assessment Calculator

## 1. Purpose & Academic Context

The **Environmental Contamination Exposure & Risk Assessment Calculator** is a local decision-support and educational web application demonstrating how raw environmental monitoring data (contaminant concentration, environmental medium, exposure pathway, and contact duration) are transformed into structured, scientifically traceable exposure and preliminary screening risk indicators.

Unlike simplified calculators that classify safety from concentration alone, this platform enforces **scientific transparency**:
- Preserves original user-entered units and values alongside normalized units.
- Applies pathway-appropriate exposure equations (Ingestion, Inhalation, Dermal).
- Attributes every parameter (`User-Entered` vs. `Default` agency reference).
- Reports **`Insufficient Scientific Data`** rather than fabricating risk values when validated toxicity parameters (`RfD`, `RfC`, `CSF`, `IUR`, or dermal `ABSd`/`Kp`) do not exist.

---

## 2. System Architecture & Module Map

```text
E:\EVS\
├── app.py                              # Streamlit entrypoint, navigation router, error guards
├── requirements.txt                    # Minimal local Python dependencies
├── pytest.ini                          # Pytest configuration
├── .streamlit/config.toml              # Light-theme & navy/teal branding lock
├── risk_engine/                        # Pure Python scientific calculation engine (UI-free)
│   ├── __init__.py
│   ├── unit_conversion.py              # Phase-safe unit & duration conversions
│   ├── toxicity_database.py            # Traceable WHO / US EPA / ATSDR / Codex database
│   ├── exposure_calculations.py        # CDI/ADD, LADD, Inhalation EC, Dermal DAD equations
│   ├── risk_calculations.py            # HQ, compatible-endpoint HI, and ILCR calculations
│   └── risk_interpretation.py          # 5-status classification & assumption caveats
├── src/                                # Application orchestration, storage, exports, & UI
│   ├── models.py                       # Dataclasses, domain constants, map_medium_category
│   ├── validation.py                   # Field-level parsing, sanitization & compatibility rules
│   ├── reference_data.py               # Compatibility adapter for ToxicityReferenceDatabase
│   ├── calculator.py                   # Connects validation -> risk_engine -> AssessmentResult
│   ├── storage.py                      # Atomic JSON snapshots, backups, Excel mirror, caching
│   ├── pdf_report.py                   # ReportLab 9-section PDF report builder
│   ├── reporting.py                    # Pandas DataFrames & 5-sheet OpenPyXL workbook exporter
│   └── ui/
│       ├── styles.py                   # Design system CSS, KPI cards, banners, formatters
│       ├── results_view.py             # 8-section Results page, indicator cards & Plotly charts
│       └── pages.py                    # Dashboard, New Assessment, History & About pages
├── data/                               # Runtime-generated local persistence (git-local)
│   ├── assessments.json                # Primary frozen assessment snapshots
│   ├── assessments.backup.json         # Automatic pre-mutation backup
│   ├── assessments_history.xlsx        # Synchronized 5-sheet Excel mirror
│   └── reference_values.json           # Configurable local toxicity reference database
└── tests/
    └── test_engine.py                  # 25 unit, boundary, export, and AppTest integration tests
```

---

## 3. End-to-End Data Flow

```text
User Input (5 Core Fields + Optional Advanced Exposure Parameters)
    │
    ▼
Input Validation (src/validation.py)
    ├── Rejects blank/invalid names, <= 0 or > 1e12 numbers, incompatible units/media/pathways
    ▼
Unit & Exposure Processing (risk_engine/unit_conversion.py, exposure_calculations.py)
    ├── Preserves original inputs; converts intra-phase units (ug <-> mg) & duration -> days/years
    ▼
Toxicity Lookup & Risk Calculation (risk_engine/toxicity_database.py, risk_calculations.py)
    ├── Retrieves route- & matrix-appropriate RfD/RfC/CSF/IUR; computes HQ, HI, ILCR
    ▼
Risk Interpretation (risk_engine/risk_interpretation.py)
    ├── Assigns Low / Moderate / High / Investigation / Insufficient Scientific Data
    ▼
Local Persistence (src/storage.py)
    ├── Atomic save to assessments.json + backup + Excel mirror + cache invalidation
    ▼
Presentation & Exports (Dashboard, Results, History, ReportLab PDF, 5-Sheet Excel)
```

---

## 4. Future Improvements

- **Multi-Media Fate & Transport:** Add optional Henry's Law volatilization and soil-to-air particulate emission factors to model cross-medium inhalation from contaminated water or soil.
- **Probabilistic Uncertainty Analysis:** Support optional Monte Carlo parameter distributions alongside deterministic defaults.
- **Specialized Biokinetic Modules:** Integrate pediatric blood-lead screening estimation (IEUBK-aligned guidance) for Lead cases.
- **Batch Field-Sample Import:** Allow importing multi-sample monitoring spreadsheets (`.xlsx`/`.csv`) for bulk screening.
