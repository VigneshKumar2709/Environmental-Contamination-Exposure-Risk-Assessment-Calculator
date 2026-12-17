# Environmental Contamination Exposure & Risk Assessment Calculator — MVP Technical & Functional Audit Report

**Audit Date:** 2026-12-17  
**Project Root:** `E:\EVS`  
**Audit Scope:** Complete read-only inspection of project structure, features, calculation engine, scientific defensibility, UI/UX, functional workflows, error handling, and technology compliance. No existing source files were modified during this audit.

---

## 1. Executive Summary

The existing **Environmental Contamination Exposure & Risk Assessment Calculator** (`E:\EVS`) is a well-structured, locally executable Python + Streamlit MVP that delivers all five requested navigation modules, deterministic screening calculations, local JSON persistence, automated `pytest` coverage (14/14 passing tests), multi-sheet Excel (`.xlsx`) export via OpenPyXL, and PDF report generation via FPDF2.

The core Python domain model, input validation, insufficient-data safeguard, and report export pipelines are genuinely functional rather than UI prototypes. However, the audit identified **several important scientific, UI/UX, and edge-case defects** that should be addressed before final academic evaluation or broader demonstration:

- **0 CRITICAL blockers** preventing the app from starting or calculating baseline cases.
- **5 HIGH-severity issues** spanning:
  1. Broken HTML card-wrapper rendering in Streamlit (`st.markdown('<div class="era-card">', ...)` closed after separate widget calls, causing Streamlit widgets to render *outside* their visual card boxes).
  2. Missing `.streamlit/config.toml` light-theme enforcement (OS dark mode causes contrast conflicts against the hardcoded `#F8FAFC` app background).
  3. Exposure duration (`exposure_duration`) does not scale Average Daily Dose (`ADD`) or differentiate subchronic vs. chronic exposure windows beyond a coarse `< 14 days` threshold.
  4. Absence of carcinogenic risk indicators (Cancer Slope Factor `CSF` / Inhalation Unit Risk `IUR`) for known human carcinogens included in the tool (`Arsenic`, `Benzene`, `Chromium (VI)`).
  5. Widespread use of deprecated `use_container_width=True` (16 call sites in `src/ui/pages.py`) flagged by Streamlit `1.68.0` for removal after `2025-12-31`.
- **7 MEDIUM-severity issues** covering chemical speciation mismatches (inorganic vs. methylmercury in food; water vs. food RfD for cadmium), unmodeled dermal and volatile-inhalation pathways, alias loss on reference edits, eager binary export generation, single-click record deletion without confirmation, inverted risk-filter behavior when all tags are deselected, and PDF table border misdrawing across page breaks.
- **4 LOW-severity issues** covering preset/text-input sync polish, missing zero-concentration advisory, lack of custom reference deletion, and missing `AppTest` coverage for negative/delete/compare UI flows.

---

## 2. Existing Project Structure

### Directory Inventory (`E:\EVS`)

| Path | Size (Bytes) | Role | Assessment |
| --- | --- | --- | --- |
| `app.py` | 2,581 | Main Streamlit entry point & sidebar router | Clean, concise orchestration |
| `src/__init__.py` | 81 | Package marker | Standard |
| `src/models.py` | 7,385 | Domain constants, `AssessmentInput`, `ExposureIndicators`, `AssessmentResult` | Well-typed dataclasses with JSON serialization |
| `src/reference_data.py` | 15,713 | Built-in WHO/EPA/Codex screening data + `ReferenceDataManager` | Configurable JSON-backed library |
| `src/calculator.py` | 22,953 | Validation, unit/duration normalization, intake & screening engine | Clear separation from UI |
| `src/storage.py` | 3,503 | Local JSON persistence (`AssessmentStorage`) + sample demo seeder | Simple, deterministic |
| `src/reporting.py` | 15,941 | Pandas summaries, OpenPyXL `.xlsx` export, FPDF2 `.pdf` report | Clean dual-export module |
| `src/ui/__init__.py` | 80 | UI subpackage marker | Standard |
| `src/ui/styles.py` | 6,879 | Custom CSS, KPI cards, page headers, risk banners | Clean helpers; card-wrapping pattern flawed in `pages.py` |
| `src/ui/pages.py` | 38,848 | All 5 page views (`Dashboard`, `New Assessment`, `Results`, `History`, `About`) | Modular, though large (890 lines) |
| `tests/test_engine.py` | 9,685 | 14 `pytest` unit, export, and `AppTest` integration tests | Good baseline; gaps in negative UI flows |
| `pytest.ini` | 42 | `pythonpath = .` and `testpaths = tests` | Ensures reliable test discovery |
| `requirements.txt` | 90 | 6 core Python dependencies | Minimal and accurate |
| `README.md` | 5,867 | Setup, run instructions, methodology, limitations | Complete and clear |
| `.venv/` | — | Python `3.14.2` virtual environment | Local runtime isolation |

### Structural Observations
- **Strengths:** Clean separation of concerns (`models` → `reference_data` → `calculator` → `storage`/`reporting` → `ui`). Business logic does not depend on Streamlit.
- **Runtime Data Directory (`data/`):** `DEFAULT_HISTORY_PATH` (`data/assessments.json`) and `DEFAULT_REFERENCE_PATH` (`data/reference_values.json`) are created dynamically on first interactive Streamlit run (`app.py` lines 49–51). Because automated tests use `tmp_path`, `E:\EVS\data\` does not exist prior to the first browser session.
- **Missing Config:** No `.streamlit/config.toml` exists to lock light theme and primary accent colors.

---

## 3. Feature-by-Feature Status

| # | Feature | Status | Evidence & Notes |
| --- | --- | --- | --- |
| 1 | **Dashboard** | **PARTIALLY WORKING** | KPI cards, Plotly pie/bar charts, and recent history table function (`pages.py:55-190`), but HTML `.era-card` containers do not wrap Plotly/DataFrame widgets visually, and `use_container_width=True` emits deprecation warnings. |
| 2 | **New Risk Assessment** | **PARTIALLY WORKING** | Form collects all 5 inputs, validates, saves, and navigates (`pages.py:232-378`). Same `.era-card` DOM wrapping issue; preset dropdown stays out of sync if text input is manually edited afterward. |
| 3 | **Contaminant input** | **FULLY WORKING** | Supports both preset selection (`CONTAMINANT_EXAMPLES`) and free-text manual entry (`pages.py:267-280`), with case-insensitive lookup and aliases in `ReferenceDataManager.lookup`. |
| 4 | **Concentration input & measurement units** | **FULLY WORKING** | Numeric input (`min_value=0.0`, `format="%.6g"`) + 6 units (`mg/L`, `µg/L`, `mg/kg`, `µg/kg`, `mg/m³`, `µg/m³`), unit-to-base normalization (`calculator.py:104-112`), and medium-unit validation (`calculator.py:88-101`). |
| 5 | **Exposure pathway selection** | **PARTIALLY WORKING** | All 5 pathways present (`models.py:26-32`) and influence intake rates/compatibility (`calculator.py:148-224`), but `Dermal contact` computes no dose/HQ and volatile `Inhalation` from water/soil has no transfer model. |
| 6 | **Exposure duration input** | **PARTIALLY WORKING** | Accepts numeric duration + `days`/`months`/`years`, converts to days, and classifies Acute/Subchronic/Chronic (`calculator.py:115-132`). However, duration does **not** scale `ADD`, `HQ`, or `Risk Level` beyond a single `< 14 days` check (`calculator.py:432`). |
| 7 | **Affected medium selection** | **FULLY WORKING** | All 6 media (`Soil`, `Groundwater`, `Surface water`, `Air`, `Food`, `Other`) implemented (`models.py:40-47`), mapped to reference benchmarks, and checked against units and pathways. |
| 8 | **Risk assessment calculation engine** | **PARTIALLY WORKING** | Deterministic Guideline Ratio, `ADD`, `RfD`/`RfC`, and `HQ` are genuinely computed in Python (`calculator.py:284-495`) with explicit insufficient-data handling. Lacks exposure frequency (`EF`), receptor age groups (child vs. adult), dermal dose, and carcinogenic risk (`CSF`/`IUR`). |
| 9 | **Risk classification** | **FULLY WORKING** | Implements `LOW RISK`, `MODERATE RISK`, `HIGH RISK`, and `INSUFFICIENT DATA` with green/yellow/red/slate banners, rationale, and non-diagnostic disclaimers (`models.py:49-66`, `styles.py:186-212`). |
| 10 | **Assessment results** | **PARTIALLY WORKING** | Displays ID, timestamp, all 5 parameters, indicators, explanation, precautions, further investigation, and PDF/Excel downloads (`pages.py:457-610`). Same `.era-card` visual wrapping flaw and eager export byte generation on every rerun. |
| 11 | **Assessment history** | **PARTIALLY WORKING** | Local JSON persistence, search, open report, and delete work (`pages.py:615-714`). However, deselecting all risk levels in `risk_filter` shows all records (`pages.py:663`), Excel export ignores active filters (`pages.py:646`), and delete has no confirmation. |
| 12 | **Previous assessment comparison** | **FULLY WORKING** | Multi-select comparison table + grouped Plotly bar chart comparing Guideline Ratios and Hazard Quotients against the `1.0` threshold (`pages.py:717-786`). |
| 13 | **PDF report generation** | **PARTIALLY WORKING** | Generates valid multi-section Latin-1 safe PDFs via `FPDF2` (`reporting.py:275-395`). `_pdf_kv_table` can misdraw cell borders if a long row triggers an automatic page break (`reporting.py:416-432`). |
| 14 | **Excel export** | **FULLY WORKING** | Multi-sheet styled `.xlsx` (`Assessment Summary`, `Exposure Indicators`, `Guidance & Methodology`) built via Pandas + OpenPyXL (`reporting.py:86-185`) and verified readable back by OpenPyXL. |
| 15 | **About the Project section** | **FULLY WORKING** | Covers environmental contamination, exposure assessment, 5 parameters, 5-step workflow cards, methodology, technology stack, and MVP limitations (`pages.py:792-890`). |

---

## 4. Calculation Engine Assessment

### 4.1 What Is Implemented (`src/calculator.py` & `src/reference_data.py`)
1. **Input Validation (`validate_inputs`):** Rejects blank contaminant names, non-finite or negative concentrations, zero/negative durations, invalid enum choices, and incompatible unit-medium combinations (e.g., `mg/kg` with `Groundwater` raises `InputValidationError`).
2. **Unit & Duration Normalization:**
   - Converts `µg/L` → `mg/L`, `µg/kg` → `mg/kg`, `µg/m³` → `mg/m³` (`÷ 1000`).
   - Converts `months` (`× 30.4375`) and `years` (`× 365.25`) into days and labels `Acute (< 14 days)`, `Subchronic (14–364 days)`, or `Chronic (≥ 1 year)`.
3. **Exposure Indicators:**
   - **Guideline Ratio:** `normalized_concentration / reference_guideline_value`.
   - **Average Daily Dose (`ADD`, `mg/kg-day`):** Computed using standard deterministic adult screening defaults (`BW = 70 kg`; drinking water `IR = 2.0 L/day`; incidental water `0.05 L/day`; incidental soil `0.0001 kg/day`; food `0.2 kg/day`; inhalation `20 m³/day`).
   - **Screening Hazard Quotient (`HQ`):** `ADD / oral_rfd` for oral pathways, or `C_air / inhalation_rfc` for Air inhalation.
4. **Classification Logic (`calculator.py:419-436`):**
   - Uses `effective_index = max(guideline_ratio, screening_hazard_quotient)`:
     - `< 0.5` → `LOW`
     - `0.5 to < 1.0` → `MODERATE`
     - `≥ 1.0` → `HIGH`, moderated to `MODERATE` if `effective_index < 2.0` and exposure is `Atypical`, `Dermal contact`, or `Acute (< 14 days)`.
5. **Insufficient-Data Safeguard:** Unknown contaminants, unmapped `"Other"` medium, or pathway-medium combinations lacking any applicable benchmark/RfD/RfC return `RISK_LEVEL_INSUFFICIENT` with the exact required message: `"Insufficient scientific reference data for a validated quantitative risk assessment."`

### 4.2 Do Inputs Influence Results & Are Classifications Scientifically Grounded?
- **Contaminant & Concentration:** Directly drive guideline lookup, `ADD`, `HQ`, and classification. Not arbitrary.
- **Concentration Units:** Properly normalized (`µg/*` vs `mg/*`).
- **Affected Medium & Pathway:** Properly govern benchmark selection, intake rate `IR`, and pathway compatibility.
- **Exposure Duration (Weakness):** Only affects the duration classification label and a binary `< 14 days` check when `1.0 ≤ effective_index < 2.0`. An exposure of `15 days` vs `30 years` yields identical `ADD`, `HQ`, and risk classification.
- **Reference Values:** Built-in benchmarks cite WHO Drinking-Water/Air Quality Guidelines, US EPA MCL/IRIS/RSLs, and Codex Alimentarius (`reference_data.py:37-260`).

### 4.3 Missing Scientific Parameters for a Defensible Quantitative Assessment
1. **Receptor Body Weight (`BW`) & Sensitive Subpopulations:** Child receptor defaults (e.g., `15 kg`, `0.78–1.0 L/day` water, `200 mg/day` soil) are critical for neurotoxicants like **Lead** and **Mercury**, where adult `70 kg` assumptions underestimate pediatric risk.
2. **Exposure Frequency (`EF`, days/year) & Averaging Time (`AT`):** Current equations implicitly assume daily exposure (`EF = 365 days/year`) over `AT = ED`.
3. **Carcinogenic Toxicity Values (`CSF` / `IUR`) & Lifetime Average Daily Dose (`LADD`):** Known carcinogens in the preset list (`Arsenic`, `Benzene`, `Chromium (VI)`) cannot be evaluated for incremental lifetime cancer risk (`ILCR = LADD × CSF`) without slope factors and a 70-year averaging time.
4. **Chemical-Specific Dermal Parameters (`ABSd`, `Kp`, Skin Surface Area `SA`, Soil Adherence `AF`):** Needed to compute dermal `ADD` and `HQ` instead of falling back to bulk medium benchmarks.
5. **Speciation & Matrix-Specific RfDs:**
   - **Mercury in Food:** Uses fish methylmercury benchmark (`0.5 mg/kg`) alongside inorganic mercuric chloride `oral_rfd` (`0.0003 mg/kg-day`) instead of methylmercury's RfD (`0.0001 mg/kg-day`), understating food HQ by `3×`.
   - **Cadmium in Food:** Applies water `oral_rfd` (`0.0005 mg/kg-day`) instead of dietary cadmium `oral_rfd` (`0.001 mg/kg-day`).
6. **Multi-Contaminant Mixture / Cumulative Hazard Index (`HI = Σ HQ`):** Only single-contaminant assessments are supported.
7. **Subchronic vs. Chronic RfDs (`RfD_subchronic`):** Chronic RfDs are applied uniformly to subchronic exposures with only a text caveat.

---

## 5. UI/UX Assessment

- **Visual Direction & Typography:** Color palette (`#0F2942` dark blue, `#0D9488` teal, `#F8FAFC` light background, green/yellow/red banners) is cohesive, academic, and uncluttered.
- **Card Container Rendering Defect (`src/ui/pages.py` + `src/ui/styles.py`):** Splitting `<div class="era-card">` and `</div>` across multiple `st.markdown(..., unsafe_allow_html=True)` calls around native Streamlit widgets (`st.plotly_chart`, `st.dataframe`, `st.text_input`, etc.) does **not** enclose those widgets in the DOM. Instead, the browser renders an empty/header-only white strip above the widgets and an orphan closing tag below. Native `st.container(border=True)` should replace HTML `div` wrappers.
- **Missing Theme Lock (`.streamlit/config.toml`):** If a user's OS/browser defaults to Dark Mode, Streamlit renders dark widget backgrounds and light text while `inject_custom_css()` forces `#F8FAFC` light background and `#0F172A` body text, risking low-contrast labels or inputs.
- **Sidebar Global CSS Selector (`styles.py:65-67`):** `section[data-testid="stSidebar"] * { color: #F1F5F9; }` is overly broad and lacks an explicit active-pill style for the currently selected navigation item.
- **Deprecated Streamlit API (`use_container_width=True`):** Triggers 6+ console deprecation warnings per page load in Streamlit `1.68.0` (scheduled for removal after `2025-12-31`; should migrate to `width="stretch"`).
- **Preset/Text Field Desync (`pages.py:267-280`):** Selecting `"Lead"` in the preset dropdown and then typing `"Nitrate"` in `"1. Contaminant Name *"` leaves `"Lead"` displayed in the preset box.

---

## 6. Functional Issues

1. **HTML Card Wrapper Failure (`pages.py`, multiple lines):** Breaks intended card framing across all 5 pages.
2. **Risk Filter Empty-Selection Bug (`pages.py:663-664`):** `if risk_filter:` skips filtering when the user clears all multiselect chips, showing *all* records instead of *no* records.
3. **Excel History Export Ignores Filters (`pages.py:646`):** `"Export All to Excel"` always serializes `results` rather than offering or respecting `filtered`.
4. **PDF Table Page-Break Border Bug (`reporting.py:416-432`):** If `_pdf_kv_table` spans a page break mid-row, `pdf.rect(12, y_start, ..., row_end - y_start)` draws borders using `y_start` from the previous page.
5. **Reference Alias Loss on Update (`reference_data.py:390`):** `upsert_contaminant` hardcodes `"aliases": []`, wiping existing aliases if a built-in contaminant (e.g., `"Lead"` with `"pb"`) is updated via the UI.
6. **No Confirmation on Delete (`pages.py:708-713`):** Single click permanently deletes an assessment record from `data/assessments.json`.
7. **No Delete Action for Custom Reference Entries (`pages.py:381-451`):** Users can add/update or reset the entire library to defaults, but cannot delete a single erroneous custom entry.
8. **Eager Export Computation (`pages.py:504, 513, 646`):** PDF and Excel byte buffers are regenerated on every Streamlit rerun regardless of whether the user downloads them.
9. **Zero-Concentration Input Allowed (`calculator.py:58`, `pages.py:286`):** `concentration = 0.0` passes validation silently as `LOW RISK` without distinguishing non-detect/zero entries from measured detections.
10. **Gaps in Automated UI Test Coverage (`tests/test_engine.py`):** Tests verify engine logic, exports, and sample submission, but do not exercise invalid form submission, record deletion, history filtering, case comparison UI, or custom reference creation through `AppTest`.

---

## 7. Scientific and Technical Issues (Classified by Severity)

| Severity | ID | Category | Issue Summary & Location |
| --- | --- | --- | --- |
| **HIGH** | H1 | UI/UX | `.era-card` HTML wrapper split across `st.markdown` calls fails to wrap Streamlit widgets (`src/ui/pages.py`). |
| **HIGH** | H2 | UI/UX | Missing `.streamlit/config.toml` light-theme lock causes dark-mode OS contrast mismatches (`E:\EVS`). |
| **HIGH** | H3 | Technical | Deprecated `use_container_width=True` used 16 times in `src/ui/pages.py` (flagged for removal in Streamlit > `2025-12-31`). |
| **HIGH** | H4 | Scientific | `Exposure Duration` does not scale `ADD`/`HQ` and only influences classification via a `< 14 days` check (`src/calculator.py:170-224, 432`). |
| **HIGH** | H5 | Scientific | Missing carcinogenic risk modeling (`CSF`/`IUR` + `LADD`) for listed human carcinogens `Arsenic`, `Benzene`, `Chromium (VI)` (`src/calculator.py`, `src/reference_data.py`). |
| **MEDIUM** | M1 | Scientific | Speciation/matrix mismatches: Mercury food uses inorganic `oral_rfd` (`0.0003`) instead of methylmercury (`0.0001`); Cadmium food uses water `oral_rfd` (`0.0005`) instead of food (`0.001`) (`src/reference_data.py:137-143, 214-219`). |
| **MEDIUM** | M2 | Scientific | `Dermal contact` calculates no dermal dose (`ABSd`/`Kp`/`SA`/`AF` missing) and applies a fixed `< 2.0` downgrade (`src/calculator.py:429-431`). |
| **MEDIUM** | M3 | Scientific | Missing child/sensitive-receptor scenario presets (e.g., `15 kg` child body weight, `200 mg/day` soil) despite pediatric sensitivity notes (`src/calculator.py:39-44`). |
| **MEDIUM** | M4 | Functional | `Assessment History` `risk_filter` shows all records when empty (`src/ui/pages.py:663-664`), and Excel export ignores active filters (`src/ui/pages.py:646`). |
| **MEDIUM** | M5 | Technical | `_pdf_kv_table` border rectangle breaks if a row crosses a PDF page boundary (`src/reporting.py:416-432`). |
| **MEDIUM** | M6 | Functional | `ReferenceDataManager.upsert_contaminant` resets `"aliases": []` when editing existing entries (`src/reference_data.py:390`). |
| **MEDIUM** | M7 | Functional | Single-click `Delete Record` lacks confirmation (`src/ui/pages.py:708-713`). |
| **LOW** | L1 | UI/UX | Contaminant preset selectbox remains on prior selection if user edits text input manually (`src/ui/pages.py:267-280`). |
| **LOW** | L2 | Functional | Cannot delete individual custom contaminants from Configurable Reference Data UI (`src/ui/pages.py:381-451`). |
| **LOW** | L3 | Scientific | `concentration == 0.0` does not display a "Non-detect / Zero concentration" informational note (`src/calculator.py:58`). |
| **LOW** | L4 | QA / Tests | `tests/test_engine.py` lacks `AppTest` coverage for validation error display, delete, filter, and custom reference UI forms. |

---

## 8. Missing Features (Relative to Academic & Engineering Completeness)

- **Receptor Profile Selector (Adult vs. Child Screening Defaults):** Standard academic addition to demonstrate sensitivity of `ADD` and `HQ` to body weight and intake rates.
- **Exposure Frequency (`EF`, days/year) Input:** Allows modeling intermittent vs. daily residential exposure.
- **Optional Carcinogenic Risk Indicator (`ILCR`):** For carcinogens with published `CSF`/`IUR`.
- **Confirmation / Clear-All Controls in Assessment History & Reference Data:** Single-entry delete in reference manager and confirmation guard on history deletion.
- **Filtered Excel Export Option:** Export either all history or only filtered records.
- **Batch CSV/Excel Import (Optional):** Not required for MVP, but useful for evaluating multiple documented field samples.

---

## 9. Technology Compliance Check

| Requirement | Status | Verification |
| --- | --- | --- |
| **Python** (core language & calculation engine) | **COMPLIANT** | Python `3.14.2`; all logic in `src/calculator.py`, `src/models.py`, `src/reference_data.py`. |
| **Streamlit** (UI) | **COMPLIANT** | Streamlit `1.68.0` in `app.py` and `src/ui/`. |
| **Pandas** (data processing) | **COMPLIANT** | Pandas `3.1.2` in `src/reporting.py` and `src/ui/pages.py`. |
| **OpenPyXL** (Excel export) | **COMPLIANT** | OpenPyXL `3.1.5` in `src/reporting.py` (`.xlsx` generation). |
| **PDF & Charts** (allowed supporting Python libs) | **COMPLIANT** | `fpdf2 2.9.0` (PDF) and `plotly 7.2.0` (charts); `pytest 9.2.0` (testing). |
| **No React / Next.js / Node.js / MongoDB / Supabase / External or Paid APIs** | **COMPLIANT** | Zero prohibited frameworks, databases, or external API calls; runs 100% locally. |

---

## 10. Recommended Improvements & Prioritized Development Roadmap

### Phase 1 — Immediate Fixes (UI Rendering, Theme, & Functional Bugs)
1. *(Completed in Stage 2)* **Replace HTML `.era-card` wrappers with `st.container(border=True)`** across `src/ui/pages.py` and remove orphan `</div>` tags (**H1**).
2. *(Completed in Stage 2)* **Add `.streamlit/config.toml`** pinning `[theme] base="light"`, `primaryColor="#0D9488"`, `backgroundColor="#F8FAFC"`, `secondaryBackgroundColor="#FFFFFF"`, `textColor="#0F172A"`, and refine sidebar active-item styling in `src/ui/styles.py` (**H2**).
3. *(Completed in Stage 2)* **Replace all `use_container_width=True` calls with `width="stretch"`** across `src/ui/pages.py` to eliminate Streamlit deprecation warnings (**H3**).
4. *(Completed in Stage 2)* **Fix History filtering & export:** Filter unconditionally by `risk_filter` (empty selection = 0 rows) and export `filtered` records when filters are active (**M4**).
5. *(Partially completed in Stage 2: delete confirmation **M7** added; **M5** and **M6** deferred to engine/reporting stage)* **Add delete confirmation** on History deletion (**M7**), preserve existing `aliases` in `upsert_contaminant` (**M6**), and guard `_pdf_kv_table` against page-break border artifacts (**M5**).

### Phase 2 — Scientific & Calculation Engine Enhancements
6. **Add optional Receptor Profile (Adult `70 kg` vs. Child `15 kg`) and Exposure Frequency (`EF`, days/year)** with safe defaults so existing 5-parameter workflows remain 1-click simple while making `ADD` and `HQ` responsive to exposure frequency and receptor sensitivity (**H4, M3**).
7. **Support Carcinogenic Slope Factors (`oral_csf` / `inhalation_iur`)** for `Arsenic`, `Benzene`, and `Chromium (VI)` to report illustrative `ILCR` alongside non-cancer `HQ` (**H5**).
8. **Fix matrix/speciation-specific RfDs** (differentiate food vs. water RfDs for `Mercury` and `Cadmium`) and document dermal screening limitations explicitly (**M1, M2**).

### Phase 3 — Polish & QA Expansion
9. **Sync contaminant preset vs. manual text input** and allow deleting custom entries in Configurable Reference Data (**L1, L2**).
10. **Flag `concentration == 0.0`** as a non-detect / zero-value screening note (**L3**).
11. **Expand `tests/test_engine.py`** with `AppTest` coverage for validation errors, history filtering, deletion, case comparison, and reference-data UI edits (**L4**).

---

## 11. UI/UX Redesign Improvements Completed (Stage 2)

Following the initial audit, the UI/UX layer was upgraded without modifying the underlying calculation formulas, risk-assessment methodology, reference library logic, or PDF/Excel export pipelines.

### Completed Improvements
- **Native Card Framing (`H1` Resolved):** Replaced all split HTML `<div class="era-card">` wrappers in `src/ui/pages.py` with native `st.container(border=True)` containers styled via `[data-testid="stVerticalBlockBorderWrapper"]` in `src/ui/styles.py` so charts, dataframes, and form controls are properly enclosed in white bordered cards.
- **Light Theme Lock & Sidebar Highlighting (`H2` Resolved):** Added `.streamlit/config.toml` pinning `base = "light"` (`primaryColor = "#0D9488"`, `backgroundColor = "#F8FAFC"`, `secondaryBackgroundColor = "#FFFFFF"`, `textColor = "#0F172A"`), refined sidebar CSS in `src/ui/styles.py` with explicit active-route teal pill highlighting (`label:has(input:checked)`), and updated `app.py` sidebar headings.
- **Streamlit API Modernization (`H3` Resolved):** Replaced all 16 deprecated `use_container_width=True` arguments in `src/ui/pages.py` with `width="stretch"`, eliminating Streamlit `1.68.0` deprecation warnings.
- **Structured Three-Section Input Form:** Reorganized **New Risk Assessment** into clearly labeled bordered cards: **A. Contaminant Information**, **B. Exposure Information**, and **C. Environmental Information**, with a prominent full-width **Calculate Risk** button.
- **Dashboard & Results Polish:** Added uniform-height KPI cards with descriptive subtitles, streamlined quick-navigation actions on **Dashboard** and **Assessment Results**, and consistent `Date (UTC)` formatting.
- **History Filtering, Filtered Export & Safe Deletion (`M4`, `M7` Resolved):** Fixed `risk_filter` so deselecting all status chips yields zero matching rows instead of all rows, updated History Excel export to export filtered records when filters are active, and added a `Confirm delete` checkbox guard before deleting any record.

### Remaining Issues (Intentionally Preserved During UI/UX Stage)
- **Scientific / Calculation Engine:** `H4` (duration scaling / `EF` / averaging time), `H5` (carcinogenic `CSF`/`IUR` + `LADD`), `M1` (Mercury/Cadmium food speciation `oral_rfd`), `M2` (dermal dose parameters), `M3` (child receptor profile), and `L3` (zero-concentration advisory).
- **Reporting & Reference Data Backend:** `M5` (`_pdf_kv_table` page-break border edge case in `src/reporting.py`), `M6` (`aliases: []` reset in `upsert_contaminant`), and `L2` (single-entry deletion in reference manager).
- **Minor UI / QA Polish:** `L1` (preset dropdown visual sync when typing custom name) and `L4` (adding permanent `AppTest` cases for delete/filter/error UI paths into `tests/test_engine.py`).

### Post-Redesign Verification
- `E:\EVS\.venv\Scripts\pytest.exe -v`: **14 passed in 4.46s** with zero warnings.
- Interactive `AppTest` probe verified validation error handling, Sample Demonstration Case submission, Assessment Results rendering, empty History filter warning, delete confirmation checkbox gating, and deletion without exceptions or deprecation warnings.
- Live Streamlit server startup probe (`--server.headless true --server.port 8512`) returned `200 ok` on `/_stcore/health`.

---

## 12. Input Management & Data Validation Implementation (Stage 3)

### Features Implemented
- **Dedicated Validation Module (`src/validation.py`):** Implemented `sanitize_contaminant_name`, `parse_positive_number`, `validate_pathway_medium_compatibility`, `validate_unit_medium_compatibility`, `validate_raw_form_inputs`, and `get_pathway_explanation`.
- **Contaminant Suggestions & Manual Sync (`src/models.py`, `src/ui/pages.py`):** Expanded `CONTAMINANT_EXAMPLES` (`Lead`, `Arsenic`, `Mercury`, `Cadmium`, `Chromium (VI)`, `Benzene`, `Toluene`, `Nitrate`, `Copper`) and added two-way synchronization between the suggestion dropdown and manual text input (`L1` resolved).
- **Scientific Notation & Decimal Numerical Parsing (`src/ui/pages.py`):** Updated concentration and exposure duration fields to validated text inputs accepting decimals and scientific notation (e.g., `0.015`, `1.5e-4`) while rejecting alphabetic, empty, negative, or zero values.
- **Exposure Pathway Labels & Explanations (`src/models.py`, `src/ui/pages.py`):** Standardized selectable pathways to `Ingestion`, `Drinking contaminated water`, `Inhalation`, `Dermal contact`, and `Consumption of contaminated food` (preserving `LEGACY_PATHWAY_ALIASES = {"Direct ingestion": "Ingestion"}` for legacy JSON records) and added live contextual explanations beneath the pathway selector.
- **Custom `"Other"` Affected Medium (`src/ui/pages.py`, `src/models.py`, `src/calculator.py`):** Selecting `Other` dynamically reveals a required `"Specify Affected Medium *"` input; the custom medium is stored in `AssessmentInput.affected_medium` alongside `medium_category = "Other"` without guessing unverified medium benchmarks.
- **Field-Level Errors & Submission Success Feedback (`src/ui/pages.py`):** Errors are rendered directly beneath the offending input fields (`form_field_errors`), blocking submission until valid; valid submissions display a confirmation banner on **Assessment Results**.

### Validation Rules Enforced
1. **Contaminant Name:** Required; whitespace trimmed/collapsed; max 100 chars; must contain letters and only valid chemical characters (`A-Za-z0-9\s-(),./+'`).
2. **Concentration:** Required; finite positive float (`> 0`), decimals and scientific notation supported; negative, zero (`0`), `NaN`/`inf`, and non-numeric values rejected; original value and unit (`mg/L`, `µg/L`, `mg/kg`, `µg/kg`, `mg/m³`, `µg/m³`) preserved; only valid intra-phase conversions (`µg/*` ↔ `mg/*`) allowed. *(Note: `validate_inputs` was updated from `>= 0` to `> 0` to reject zero-concentration contamination entries as required.)*
3. **Exposure Duration:** Required; finite positive float (`> 0`); `days`, `months`, `years` normalized to days while preserving original duration and unit.
4. **Cross-Field Compatibility:**
   - **Unit vs. Medium:** Aqueous media (`Groundwater`, `Surface water`) require `mg/L` or `µg/L`; solid/food media (`Soil`, `Food`) require `mg/kg` or `µg/kg`; `Air` requires `mg/m³` or `µg/m³`.
   - **Pathway vs. Medium:** `Drinking contaminated water` → water media; `Consumption of contaminated food` → `Food`; `Inhalation` → `Air`; `Dermal contact` → water media or `Soil`; `Ingestion` → water media or `Soil`/`Food`. Custom `"Other"` media bypass strict medium-specific locking and report insufficient reference data transparently.

### Data Storage & Persistence Details (`src/storage.py`)
- Persists full structured `AssessmentResult` JSON records locally to `data/assessments.json` using atomic write-and-replace (`.tmp` → `.replace`) so existing records are preserved across restarts and new submissions.
- Enforces unique `assessment_id` generation (`ERA-YYYYMMDD-XXXXXX`) with collision checking in `AssessmentStorage.save`.
- Quarantines unreadable/corrupted JSON files to `assessments.corrupt.bak` with `last_warning` surfacing instead of crashing.
- Exposes `AssessmentStorage.load_dataframe()` using Pandas for standardized tabular inspection.

### Tests Performed (Stage 3)
- `E:\EVS\.venv\Scripts\pytest.exe -v`: **17 passed in 4.60s** covering all 12 required scenarios (valid case, empty/invalid contaminant, negative/zero/alphabetic concentration, scientific notation, missing/negative/zero duration, missing/incompatible pathway, custom contaminant, custom `"Other"` medium, multi-unit conversions, storage restart persistence, duplicate ID prevention, corrupted JSON recovery, PDF/Excel exports, and end-to-end `AppTest` UI validation & persistence).

### Remaining Issues
- **Scientific / Calculation Engine:** `H4` (duration scaling / `EF` / averaging time), `H5` (carcinogenic `CSF`/`IUR` + `LADD`), `M1` (Mercury/Cadmium food speciation `oral_rfd`), `M2` (dermal dose parameters), and `M3` (child receptor profile).
- **Reporting & Reference Data Backend:** `M5` (`_pdf_kv_table` page-break border edge case in `src/reporting.py`), `M6` (`aliases: []` reset in `upsert_contaminant`), and `L2` (single-entry deletion in reference manager).

---

## 13. Scientific Exposure & Risk Calculation Engine (Stage 4)

All scientific, reporting, and reference-database gaps flagged in the initial audit (`H4`, `H5`, `M1`, `M2`, `M3`, `M5`, `M6`, `L2`) have now been resolved through a dedicated `risk_engine/` package separated from the Streamlit UI.

### Architecture (`risk_engine/`)
- `risk_engine/unit_conversion.py` — Phase-safe conversions (`mg/L` ↔ `µg/L`, `mg/kg` ↔ `µg/kg`, `mg/m³` ↔ `µg/m³`; rejects cross-media conversions) and duration normalization (`days`, `months`, `years`).
- `risk_engine/toxicity_database.py` — Traceable reference database (`ToxicityReferenceDatabase`) recording organization (`US EPA`, `WHO`, `ATSDR`, `FAO/WHO Codex`), source document, publication year, route, medium, unit, target toxicological endpoint, and RAGS Part E dermal factors (`ABSd`, `Kp`, `GIABS`). Preserves aliases on edit (`M6` resolved) and supports entry deletion (`L2` resolved).
- `risk_engine/exposure_calculations.py` — Pathway-specific deterministic equations (`CDI/ADD`, `LADD`, US EPA RAGS Part F inhalation `EC`, and RAGS Part E dermal `DAD_soil` / `DAD_water`) plus `Adult (Default)` / `Child (Default)` / `Custom` exposure assumptions with `[User-provided]` vs `[Default]` attribution (`H4`, `M2`, `M3` resolved).
- `risk_engine/risk_calculations.py` — Computes `HQ` (`ADD / RfD` or `EC / RfC`), `Cancer Risk` (`LADD × CSF` or `EC_lifetime × IUR`, resolving `H5`), and compatible-endpoint cumulative `Hazard Index` (`HI = Σ HQ` grouped strictly by `target_endpoint`).
- `risk_engine/risk_interpretation.py` — Implements the five standardized statuses: `Preliminary Screening Concern: Low`, `Preliminary Screening Concern: Moderate`, `Preliminary Screening Concern: High`, `Insufficient Scientific Data`, and `Further Investigation Required`.

### Implemented Formulas & Traceable Defaults
1. **Ingestion (`Drinking contaminated water`, `Ingestion`, `Consumption of contaminated food`):**
   - `CDI / ADD = (C × IR × EF × ED) / (BW × AT_nc)` (`mg/kg-day`, `AT_nc = ED × 365`)
   - `LADD = (C × IR × EF × ED) / (BW × AT_c)` (`mg/kg-day`, `AT_c = LT × 365`, default `LT = 70 yr`)
2. **Inhalation (`Air`):**
   - `EC_nc = (C_air × ET × EF × ED) / (ED × 365 × 24)` (`mg/m³`); `HQ = EC_nc / RfC`
   - `EC_lifetime = (C_air × ET × EF × ED) / (LT × 365 × 24)`; `Cancer Risk = EC_lifetime (µg/m³) × IUR`
3. **Dermal Contact (`Soil` / `Water`, US EPA RAGS Part E):**
   - Soil: `DAD_soil = (C_soil × 10^-6 × SA × AF × ABSd × EF × ED) / (BW × AT)`
   - Water: `DA_event = Kp × C_water × 10^-3 × t_event`; `DAD_water = (DA_event × EV × SA × EF × ED) / (BW × AT)`
   - Route-adjusted `RfD_dermal = RfD_oral × GIABS` and `CSF_dermal = CSF_oral / GIABS`. When `ABSd`, `Kp`, or `GIABS` is unavailable, dermal HQ/CR is omitted and `Insufficient Scientific Data` is returned.

### Sample Demonstration Case Verification (Lead, 0.015 mg/L, Drinking Water, 1 Year, Groundwater)
- Computed `CDI / ADD = 0.00042857 mg/kg-day` using adult defaults (`BW = 70 kg`, `IR = 2.0 L/day`, `EF = 365 d/yr`).
- No `RfD` or `CSF` is invented for Lead; therefore `HQ` and `Cancer Risk` are not computed and the status is **`Insufficient Scientific Data`** for quantitative dose-response risk assessment, while noting the WHO `0.010 mg/L` provisional guideline (`1.50×`) and US EPA `0.015 mg/L` Action Level as context requiring blood-lead biokinetic evaluation.

### Verification Summary (Stage 4)
- `E:\EVS\.venv\Scripts\pytest.exe -v`: **21 passed in 4.18s** with zero warnings (including hand-verified math assertions for Arsenic ingestion HQ & 1-yr vs 30-yr LADD/ILCR, Mercury inhalation EC/HQ, Arsenic vs Mercury dermal DAD/missing factors, Lead sample case, child/custom EF overrides, compatible-endpoint Hazard Index, cross-phase conversion rejection, PDF/Excel exports, and `AppTest` UI checks).
- Live Streamlit server check (`--server.headless true --server.port 8514`) returned `200 ok` on `/_stcore/health`.

### Remaining Limitations
- Does not model chemical-specific environmental transport (e.g., soil-to-vapor volatilization or groundwater-to-indoor-air attenuation factors).
- Does not replace site-specific probabilistic risk assessment (Monte Carlo) or biokinetic blood-lead models (IEUBK / ALM).
- Non-cancer screening applies chronic `RfD`/`RfC` values across acute/subchronic durations when separate subchronic toxicity values are not configured.

---

## 14. Assessment Results Module, Visualizations & Scientific Explanations (Stage 5)

### Completed Features (`src/ui/results_view.py`, `src/ui/pages.py`, `app.py`)
- **8-Section Assessment Results Architecture:**
  1. **Assessment Overview:** Clean metric cards displaying Assessment ID, UTC timestamp, Contaminant, Concentration & unit (plus normalized value), Exposure pathway, Duration, Affected medium, and Case notes, alongside PDF and Excel export buttons.
  2. **Risk Assessment Status:** Color-coded status banner (`Low`, `Moderate`, `High`, `Insufficient Scientific Data`, `Further Investigation Required`) paired with explicit **"What this result means"** and **"What this result does not mean"** explanations.
  3. **Calculated Indicators:** Six individual indicator cards (**A. CDI**, **B. ADD / DAD / Inhalation EC**, **C. LADD**, **D. Hazard Quotient (HQ)**, **E. Compatible-Endpoint Hazard Index (HI)**, **F. Lifetime Cancer Risk (ILCR)**). Unavailable indicators display `"Not Calculated"` and an explicit scientific reason rather than zero.
  4. **Exposure Analysis:** Structured table displaying pathway, duration, frequency, intake/inhalation/dermal parameters, body weight, and averaging times, explicitly differentiating `User-Entered Override` values from `Default` scientific references.
  5. **Scientific Visualizations (Plotly):**
     - *A. Exposure Timeframe Summary* (Duration, Frequency, Non-Cancer Averaging Time in days/days-per-year).
     - *B. Contaminant Concentration vs. Medium Benchmark* (strictly within the case's normalized unit).
     - *C. Risk Indicator Visualization* (HQ/HI against `HQ = 1.0` threshold and log-scale ILCR against US EPA `1.0E-6` and `1.0E-4` target bounds—never plotting missing values as zero).
     - *D. Compatible Assessment Comparison* comparing stored assessments, plotting concentration bars only for matching normalized unit phases and flagging incompatible media/units via `Incompatible Unit Guard`.
  6. **View Calculation Details (`st.expander("View Calculation Details")`):** Displays exact formulas, substituted numerical expressions, units, scientific reference sources, missing parameters, and methodology notes.
  7. **Understanding Your Assessment:** Plain-language guide explaining what the contaminant is, what the exposure pathway represents, why the medium matters, what calculated indicators mean, and appropriate next steps without medical or regulatory compliance claims.
  8. **Recommendations:** Context-aware precautionary actions and further investigation steps with explicit non-diagnostic advisory note.

### Verification Summary (Stage 5)
- `E:\EVS\.venv\Scripts\pytest.exe -v`: **22 passed in 6.93s** with zero warnings, including `test_results_module_sections_charts_and_compatible_comparison` verifying `"View Calculation Details"`, `"Understanding Your Assessment"`, indicator cards, Lead `Insufficient Scientific Data` rendering, and incompatible-unit comparison guarding (`Soil mg/kg` vs `Groundwater mg/L`).
- Live Streamlit server check (`--server.headless true --server.port 8515`) returned `200 ok` on `/_stcore/health`.

### Remaining Limitations
- Same scientific scope boundaries noted in Section 13 (single-chemical transport/volatilization factors, probabilistic Monte Carlo modeling, and biokinetic blood-lead modeling remain outside MVP scope).

---

## 15. Assessment History & Local Data Management System (Stage 6)

### Implemented Features
- **Local Persistence, Backups & Excel Synchronization (`src/storage.py`):**
  - Preserved `data/assessments.json` as the primary structured snapshot store (recording Assessment ID, UTC timestamp/date/time, original & normalized inputs, pathway/assumptions, calculated indicators, formula identifiers, `reference_db_version`, status, explanation, and recommendations without recalculating old records on retrieval).
  - Added automatic pre-mutation rolling backup (`assessments.backup.json`), atomic `.tmp` → `.replace` writes, and synchronized local Excel mirror (`assessments_history.xlsx` via `generate_excel_bytes`).
  - Added `@st.cache_data` file-stat-keyed caching (`_cached_read_history` keyed on path, `mtime_ns`, and byte size) with immediate cache invalidation on `save()` and `delete()`.
- **Data Integrity Safeguards (`src/storage.py`):**
  - `_validate_stored_record()` skips incomplete/malformed records with a visible warning rather than crashing.
  - Quarantines unreadable JSON files to `.corrupt.bak`.
  - Prevents duplicate `assessment_id` collisions on `save()`.
- **Dashboard Real-Data Integration (`app.py`, `src/ui/pages.py`):**
  - Removed automatic sample record seeding from `app.py` startup so production Dashboard and History views display 100% actual user-stored records (while keeping the 1-click `"Load Sample Demonstration Case (Lead)"` button on **New Risk Assessment**).
  - Added a 5th KPI card (`Insufficient Data`) alongside `Total Assessments`, `Low Concern`, `Moderate Concern`, and `High Concern`.
- **Assessment History Page Upgrades (`src/ui/pages.py`):**
  - Added coordinated multi-criteria filtering (Search across ID/Contaminant/Pathway/Medium, Date range, Contaminant, Exposure Pathway, Affected Medium, Assessment Status) and a `Clear Filters` button.
  - Added pagination controls (`Rows per page`: 10/25/50 and `Page` selector).
  - Added inline **Stored Assessment Snapshot** inspection displaying frozen inputs, assumptions, formula IDs, reference DB version, indicators, references, and recommendations without recalculation.
  - Added scientific compatibility warnings (`Scientific Comparison Limitation`) preventing cross-medium/cross-unit concentration chart comparisons and gating `Delete Record` behind an explicit per-record confirmation checkbox.

### Verification Summary (Stage 6)
- `E:\EVS\.venv\Scripts\pytest.exe -v`: **23 passed in 7.06s** with zero warnings, including `test_history_search_filters_comparison_delete_and_dashboard_sync` and `test_storage_persistence_restart_duplicates_and_corruption` (verifying backup creation, `.xlsx` mirror creation, invalid/duplicate record handling, corrupted JSON quarantine, search/Clear Filters, scientific comparison warnings, confirmed deletion, and Dashboard synchronization).
- Live Streamlit server check (`--server.headless true --server.port 8516`) returned `200 ok` on `/_stcore/health`.

### Remaining Issues
- None blocking MVP demonstration; future enhancements remain probabilistic Monte Carlo exposure modeling, chemical fate/transport attenuation models, and biokinetic blood-lead (IEUBK/ALM) integration.

---

## 16. ReportLab PDF & 5-Sheet Excel Export System (Stage 7)

### Completed Features
- **ReportLab PDF Report Generator (`src/pdf_report.py`, `requirements.txt`):**
  - Replaced `fpdf2` with `reportlab>=4.1.0` (`reportlab 5.1.3` installed).
  - Implemented `build_reportlab_pdf_bytes()` with custom running headers on content pages, `"Page X of Y"` numbered footers (`_NumberedReportCanvas`), clean navy/teal styling, `KeepTogether` pagination guards, and all nine required sections:
    - **A. Report Cover** (Application name, title, Assessment ID, assessment date/time, report generation date, DB version, demo banner when applicable, and preview disclaimer).
    - **B. Executive Summary** (color-coded screening status banner, primary parameter summary, and narrative findings).
    - **C. Contamination Information** (all 5 case-study inputs with original units, normalized values, compatibility, and case notes).
    - **D. Exposure Assessment** (table explicitly separating `User-Entered` inputs/overrides from `Assumed` defaults with citations).
    - **E. Scientific Calculations** (`CDI`, `ADD / DAD / Inhalation EC`, `LADD`, `HQ`, compatible-endpoint `HI`, and `Lifetime Cancer Risk` showing formula, substituted values, result, and units—or clear `"Not Calculated"` reason without substituting zero).
    - **F. Risk Assessment Findings & Limitations**.
    - **G. Recommendations**.
    - **H. Scientific References** (traceable organization, document, reference value, unit, source info, and publication date—never fabricated).
    - **I. Disclaimer** (exact required regulatory/medical disclaimer text).
- **5-Sheet Formatted Excel Export (`src/reporting.py`):**
  - Implemented `generate_excel_bytes()` using Pandas + OpenPyXL producing:
    1. `Assessment Summary`
    2. `Exposure Parameters`
    3. `Calculation Results` (preserving `None` for unavailable indicators—never zero)
    4. `Scientific References`
    5. `Assessment History`
  - Added worksheet title banners, bold frozen headers (`freeze_panes = "A4"`), auto-filters, thin borders, `yyyy-mm-dd hh:mm:ss` date formatting, `0.0000` / `0.00E+00` number formatting, and `CellIsRule` conditional formatting for Assessment Status.
- **Safe Export Integration (`src/ui/results_view.py`, `src/ui/pages.py`):**
  - Bound PDF and Excel download buttons strictly to the selected `assessment_id` (`dl_pdf_<id>`, `dl_xlsx_<id>`, `dl_history_xlsx`) with `try/except` UI error guards so export failures never crash the application.

### Verification Summary (Stage 7)
- `E:\EVS\.venv\Scripts\pytest.exe -v`: **23 passed in 10.98s** with zero warnings.
- `test_pdf_and_excel_exports` verified ReportLab PDF stream text (Assessment ID, contaminant, US EPA citation, `Page 1 of`, and exact disclaimer), insufficient-data PDF rendering, all 5 Excel worksheets, frozen headers, auto-filters, conditional formatting, `None` preservation for unavailable Lead HQ, and zero-crash empty history export.
- Live Streamlit server check (`--server.headless true --server.port 8517`) returned `200 ok` on `/_stcore/health`.

### Remaining Issues
- None blocking MVP delivery or academic demonstration.

---

## 17. Full-Platform System Integration & End-to-End Verification (Stage 8)

### Integration Work Completed
- **Eliminated Cross-Module Duplication:**
  - Centralized `map_medium_category()` in `src/models.py` (reused across `src/calculator.py`, `src/pdf_report.py`, and `src/ui/pages.py`).
  - Centralized `format_assessment_option()` and `format_timestamp_utc()` in `src/ui/styles.py` (reused across `src/ui/pages.py` and `src/ui/results_view.py`).
  - Removed unused imports in `src/ui/pages.py`.
- **Session-State & Rerun Consistency Fixes:**
  - Scoped **Advanced Exposure Parameters** widget keys (`adv_prefix = f"adv_{eff_profile}_{exposure_pathway}_{affected_medium}"`) in `src/ui/pages.py` so changing Receptor Profile (`Adult` ↔ `Child`), Pathway, or Medium immediately refreshes default `BW`, `IR`, and dermal/inhalation parameters instead of retaining stale Streamlit widget state.
  - Sanitized `hist_compare_ids` and `results_compare_<id>` in `st.session_state` against live stored IDs so deleting a record that was selected for comparison never triggers a `StreamlitAPIException`.
- **Historical Snapshot Reference Preservation:**
  - Updated `_collect_scientific_references()` in `src/pdf_report.py` to fall back to stored `reference_guideline_source`, `reference_dose_source`, and `cancer_slope_source` on `ExposureIndicators` so archived assessments remain reproducible in PDF exports even if the live reference library is later modified or cleared.
- **Top-Level Error Resilience (`app.py`, `src/ui/pages.py`):**
  - Added startup initialization, calculation/save, and page-render `try/except` guards so individual module failures display clear user-facing errors without crashing the platform.

### Connected Module Data Flow
`New Risk Assessment Form (src/ui/pages.py)` → `Input Validation (src/validation.py)` → `Risk Engine (risk_engine/ + src/calculator.py)` → `Local Storage & Excel Mirror (src/storage.py)` → `Dashboard KPIs & Charts (src/ui/pages.py)` + `Assessment Results (src/ui/results_view.py)` + `Assessment History & Comparison (src/ui/pages.py)` → `ReportLab PDF & 5-Sheet Excel Exports (src/pdf_report.py, src/reporting.py)`.

### End-to-End Verification Results
- `test_end_to_end_full_platform_workflow` in `tests/test_engine.py` verified all 13 workflow checkpoints: validation blocking invalid submissions, Child (`15 kg`) profile parameter propagation, Arsenic calculation & local storage persistence, PDF & Excel ID/value parity, simulated app restart retention, insufficient-data handling (`Unknown Chemical E2E`), live Dashboard update, confirmed deletion preserving remaining records, and historical PDF reference fallback after DB removal.
- `E:\EVS\.venv\Scripts\pytest.exe -v`: **24 passed** with zero warnings.
- Live Streamlit server check (`--server.headless true --server.port 8518`) returned `200 ok` on `/_stcore/health`.

### Remaining Integration Issues
- None identified; all modules operate cohesively with 100% local execution.
