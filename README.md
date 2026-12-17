# Environmental Contamination Exposure & Risk Assessment Calculator

A locally executable, scientifically transparent Python and Streamlit platform designed for academic and preliminary environmental screening assessments. The application evaluates documented contamination cases across five primary parameters, computes pathway-specific exposure indicators (`CDI`, `ADD`, `DAD`, `EC`, `LADD`) and risk metrics (`HQ`, compatible-endpoint `HI`, `ILCR`), persists assessment history locally, and exports structured **ReportLab PDF** reports and **5-sheet OpenPyXL Excel** workbooks.

---

## Key Features

- **Real-Data Dashboard:** Displays live KPI counts (`Total`, `Low Concern`, `Moderate Concern`, `High Concern`, `Insufficient Data`), peak environmental indicators, Plotly distributions, recent activity, and a 1-click **Load Sample Demo in Form** shortcut.
- **Structured Input & Validation (`src/validation.py`):** Collects the five core case parameters (**Contaminant**, **Concentration & Unit**, **Exposure Pathway**, **Exposure Duration & Unit**, **Affected Medium** including custom `Other` media) plus optional pathway-adaptive **Advanced Exposure Parameters** (`Adult`/`Child`/`Custom` profiles). Enforces field-level validation, decimal & scientific notation parsing, and phase/pathway compatibility rules.
- **Modular Risk Calculation Engine (`risk_engine/`):** Implements US EPA RAGS pathway-specific equations (`Part A/E/F`), phase-safe unit conversions, traceable toxicity references (`US EPA`, `WHO`, `ATSDR`, `FAO/WHO Codex`), and a strict insufficient-data safeguard (never inventing `RfD` or `CSF` for contaminants such as Lead).
- **8-Section Assessment Results (`src/ui/results_view.py`):** Presents color-coded screening statuses, six individual indicator cards (showing `Not Calculated` rather than `0` when unavailable), exposure parameter attribution (`User-Entered` vs `Default`), Plotly charts, `View Calculation Details`, `Understanding Your Assessment`, and tailored recommendations.
- **Assessment History & Case Comparison:** Local JSON snapshot persistence (`data/assessments.json`) with rolling backups, synchronized `.xlsx` mirror, multi-criteria search/filters, pagination, read-only snapshot inspection, compatible-endpoint `Hazard Index` summation, and confirmation-gated deletion.
- **Professional Reports:** ReportLab multi-page PDF reports (Cover Page, Executive Summary, Calculations, References, Disclaimer, `Page X of Y`) and 5-sheet formatted Excel workbooks.

---

## Technology Stack

- **Python 3.14.2** – Calculation engine, validation, and orchestration
- **Streamlit 1.68.0** – Web interface, sidebar navigation, and caching
- **Pandas 3.1.2** – Tabular data processing and summary frames
- **OpenPyXL 3.1.5** – 5-sheet formatted Excel (`.xlsx`) export with conditional formatting
- **ReportLab 5.1.3** – Multi-section PDF report generation
- **Plotly 7.2.0** – Interactive risk, concentration, and comparison charts
- **Pytest 9.2.0** – Automated unit, integration, and `AppTest` UI verification

Runs 100% locally without external databases or paid APIs.

---

## Installation & Dependency Setup

Requires **Python 3.10 or higher** (tested on Python 3.14). No external API keys or databases are needed.

**Windows (PowerShell):**
```powershell
# 1. Navigate to the project root folder
cd <project-folder>

# 2. Create and activate an isolated virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
# 1. Navigate to the project root folder
cd <project-folder>

# 2. Create and activate an isolated virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

## Running the Application

With the virtual environment activated, launch Streamlit from the project directory (or provide the path to `app.py` from any working directory):

```bash
streamlit run app.py
```

The application opens at `http://localhost:8501` by default.

To run the automated test suite:

```bash
pytest -v
```

## Usage Instructions

1. **Dashboard**: Review live counts of stored assessments and navigate to a new screening or history.
2. **New Risk Assessment**: Enter the five primary parameters (*Contaminant*, *Concentration + Unit*, *Exposure Pathway*, *Exposure Duration*, *Affected Medium*), optionally load the **Illustrative Lead Demonstration Case**, or customize pathway-specific parameters under **Advanced Exposure Parameters**, then click **Calculate Risk**.
3. **Assessment Results**: Inspect calculated exposure indicators (`CDI`/`ADD`/`LADD`, `HQ`/`HI`, `Cancer Risk` when scientifically supported) or an explicit `Insufficient Scientific Data` notice, view Plotly charts, and expand **View Calculation Details** for equations and traceability.
4. **Export Reports**: Download a formatted **PDF Report** or **Excel Workbook** directly from **Assessment Results** or **Assessment History**.
5. **Assessment History**: Search, filter, inspect historical records without recalculation, compare compatible assessments, delete records with confirmation, or export the full history workbook.

For detailed instructions and container/cloud deployment guidance, see [USER_GUIDE.md](USER_GUIDE.md) and [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).

---

## Documentation Suite

- [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) – Architecture, module map, data flow, and future roadmap
- [CALCULATION_METHODOLOGY.md](CALCULATION_METHODOLOGY.md) – Mathematical equations, parameter tables, references, and classification thresholds
- [USER_GUIDE.md](USER_GUIDE.md) – Step-by-step evaluator and presenter walkthrough
- [FINAL_TESTING_REPORT.md](FINAL_TESTING_REPORT.md) – Executed tests, bug fixes, and stability assessment
- [MVP_AUDIT_REPORT.md](MVP_AUDIT_REPORT.md) – Stage-by-stage engineering audit log

---

## Screening Limitations

- Outputs are **preliminary educational and screening indicators**, not certified environmental assessments, medical diagnoses, or regulatory compliance rulings (`HQ <= 1` does not prove complete safety).
- Deterministic default receptor parameters are used unless customized; biokinetic blood-lead modeling (e.g., IEUBK/ALM) and multi-media volatilization transport are outside MVP scope.
