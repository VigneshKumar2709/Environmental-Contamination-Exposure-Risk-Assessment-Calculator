# User Guide — Environmental Contamination Exposure & Risk Assessment Calculator

## 1. Starting the Application

Navigate to the project root directory and run Streamlit using your virtual environment (or system Python with dependencies installed):

**Windows (PowerShell):**
```powershell
cd <project-folder>
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

**macOS / Linux:**
```bash
cd <project-folder>
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Open the local URL printed in the terminal (typically `http://localhost:8501`).

---

## 2. Navigation Overview (Left Sidebar)

1. **Dashboard:** Live counts of stored assessments, key environmental indicators, risk distribution charts, and recent activity.
2. **New Risk Assessment:** Structured form for entering contamination cases (or loading the illustrative sample demonstration case).
3. **Assessment Results:** Complete 8-section results report with indicator cards, charts, calculation breakdown, plain-language explanation, and PDF/Excel downloads.
4. **Assessment History:** Search, multi-filter, paginate, inspect stored snapshots, compare compatible cases, calculate cumulative Hazard Index (`HI`), export to Excel, and delete individual records.
5. **About the Project:** Educational background, workflow diagram, formulas, and screening limitations.

---

## 3. Running a New Assessment (Step-by-Step)

### Option A — Quick Demonstration (Lead Sample Case)
1. Click **Load Sample Demo in Form** on the Dashboard (or **Load Sample Demonstration Case (Lead)** on **New Risk Assessment**).
2. Review the prefilled illustrative parameters:
   - **Contaminant:** `Lead`
   - **Concentration:** `0.015 mg/L`
   - **Exposure Pathway:** `Drinking contaminated water`
   - **Exposure Duration:** `1 years`
   - **Affected Medium:** `Groundwater`
3. Click **Calculate Risk**.
4. Observe how the engine computes `CDI/ADD` and compares `0.015 mg/L` against the WHO `0.010 mg/L` guideline while classifying quantitative dose-response risk as **`Insufficient Scientific Data`** because Lead has no established RfD or CSF.

### Option B — Full Quantitative Case (e.g., Arsenic or Benzene)
1. Go to **New Risk Assessment**.
2. **Section A (Contaminant Information):** Select `Arsenic` (or type any custom name), enter `0.010` (or `10` with unit `µg/L` or scientific notation like `1.0e-2`).
3. **Section B (Exposure Information):** Select `Drinking contaminated water` and enter `30` `years` (or `1` `years`).
4. **Section C (Environmental Information):** Select `Groundwater` (or select `Other` to type a custom medium such as `River Sediment`).
5. *(Optional)* Expand **Advanced Exposure Parameters** to switch between `Adult (Default)` (`70 kg`) and `Child (Default)` (`15 kg`) or customize `Exposure Frequency`, `Intake Rate`, or `Lifetime Averaging Time`.
6. Click **Calculate Risk** to validate, calculate, save locally, and open **Assessment Results**.

---

## 4. Inspecting Results & Downloading Reports

On **Assessment Results**:
- Review **1. Assessment Overview** and **2. Risk Assessment Status**.
- Inspect the 6 cards in **3. Calculated Indicators** (`CDI`, `ADD/DAD/EC`, `LADD`, `HQ`, `HI`, `ILCR`). Unavailable metrics display `Not Calculated` with an explanation.
- Check **4. Exposure Analysis** to see `User-Entered Override` vs. `Default` parameters.
- Explore **5. Scientific Visualizations**, expand **View Calculation Details** for substituted equations, and read **Understanding Your Assessment** & **Recommendations**.
- Click **Download PDF Report** for a multi-page ReportLab PDF, or **Download Excel Assessment** for a 5-sheet `.xlsx` workbook.

---

## 5. Managing History & Comparing Cases

On **Assessment History**:
- Search by ID, Contaminant, Pathway, or Medium, and combine Date, Contaminant, Pathway, Medium, and Status filters (use **Clear Filters** to reset).
- Open **Stored Assessment Snapshot** to inspect frozen historical inputs/results without recalculating.
- Select 2+ records under **Compare Contamination Cases** to view side-by-side tables, compatible charts, and compatible-endpoint **Cumulative Hazard Index (`HI`)**.
- To delete a record, select it, tick **Confirm delete `<ID>`**, and click **Delete Record**.
