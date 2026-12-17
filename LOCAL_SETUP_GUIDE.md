# Local Windows Setup & Usage Guide

**Application:** Environmental Contamination Exposure & Risk Assessment Calculator  
**Operating Mode:** Local Windows Workstation (`http://127.0.0.1:8501`)

---

## 1. Quick Start (Double-Click Launch)

1. Open the project folder (`EVS`).
2. Double-click **`RUN_APP.bat`**.
3. Wait a few seconds while the launcher:
   - Detects the project directory automatically (`%~dp0`).
   - Ensures local `data\` and `reports\` directories exist.
   - Activates the `.venv` Python virtual environment.
   - Verifies required Python packages (`streamlit`, `pandas`, `openpyxl`, `reportlab`, `plotly`).
   - Starts Streamlit bound strictly to `127.0.0.1:8501` and opens your default web browser.
4. Use the application in your browser at **`http://127.0.0.1:8501`**.

> **Important:** Keep the black console window open in the background while using the calculator. Closing that window stops the local web server.

---

## 2. Project Directory Layout (Local Setup)

- `RUN_APP.bat` — One-click Windows launcher script.
- `app.py` — Streamlit application entry point.
- `.venv\` — Isolated Python virtual environment with all preinstalled packages.
- `.streamlit\config.toml` — Preconfigured light theme, telemetry disabled (`gatherUsageStats = false`), and localhost binding (`127.0.0.1:8501`).
- `data\` — Local storage directory:
  - `data\reference_values.json` — Bundled scientific reference database (required).
  - `data\assessments.json` — Saved assessment history (created automatically on first saved assessment).
  - `data\assessments.backup.json` — Automatic pre-mutation backup created before writes or deletions.
  - `data\assessments_history.xlsx` — Synchronized Excel workbook mirror of saved records.
- `reports\` — Dedicated local folder where generated PDF reports and Excel workbooks downloaded from the app are archived.

---

## 3. First-Time Setup on Another Windows Laptop

If you copy this folder to another Windows computer (or if `.venv\` is not present yet), run these commands once in **PowerShell** inside the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Once dependencies are installed, double-click **`RUN_APP.bat`** for all future launches.

---

## 4. Localhost Security

For standalone Windows usage, network exposure is locked down to your machine only:
- Both `RUN_APP.bat` (`--server.address 127.0.0.1`) and `.streamlit\config.toml` (`[server] address = "127.0.0.1"`) bind Streamlit exclusively to the loopback interface (`127.0.0.1`), preventing other devices on Wi-Fi or local networks from accessing the application.
- Streamlit's built-in CORS (`enableCORS = true`) and XSRF (`enableXsrfProtection = true`) protections remain enabled, and usage telemetry is disabled (`gatherUsageStats = false`).
- All calculations and data storage execute offline locally; no external APIs or cloud accounts are used.

---

## 5. Data Persistence & Report Storage

- **Assessment Records (`data\`):** Every submitted assessment is saved atomically (written to a temporary `.tmp` file first, then swapped into `data\assessments.json`) alongside `data\assessments.backup.json` and `data\assessments_history.xlsx`. Saved assessments survive browser refreshes, server restarts, and laptop reboots. Existing records are never deleted unless you explicitly confirm deletion of a single record inside **Assessment History**.
- **Generated Reports (`reports\`):** Whenever you click **Download PDF Report**, **Download Excel Assessment**, or **Export Complete History (.xlsx)** in the browser, the browser downloads the file and a copy is also archived in `reports\` (e.g., `reports\<ASSESSMENT_ID>_report.pdf`, `reports\<ASSESSMENT_ID>_data.xlsx`, `reports\environmental_assessments_history.xlsx`).

---

## 6. Safe Application Shutdown

To stop the application cleanly without risking interrupted operations:

1. Finish any in-progress assessment submission or file download and wait until the browser finishes updating.
2. Click inside the **`RUN_APP.bat`** console window.
3. Press **`Ctrl + C`** once and wait for the server to exit cleanly (or close the console window after activity has stopped).
4. Close the browser tab.

> Because `AssessmentStorage` writes to a temporary file before atomically replacing `data\assessments.json` and maintains `data\assessments.backup.json`, already-saved records remain protected across restarts. Avoid killing `python.exe` from Task Manager mid-action.

---

## 7. Troubleshooting

- **"Python virtual environment not found at .venv":** Open PowerShell in the project folder and run `python -m venv .venv`, `.\.venv\Scripts\Activate.ps1`, `pip install -r requirements.txt`.
- **"Missing or broken Python dependencies in .venv":** Run `.\.venv\Scripts\pip.exe install -r requirements.txt`.
- **"Port 8501 on 127.0.0.1 is already in use":** If an earlier window of the calculator is still open, close it first (or if `RUN_APP.bat` detects this app already running on `8501`, it automatically opens the active session in your browser).
- **Browser did not open automatically:** Open your browser manually and navigate to `http://127.0.0.1:8501`.
- **Running Automated Tests (Optional):** Run `.\.venv\Scripts\pytest.exe -v` in PowerShell inside the project folder to verify all scientific and UI tests pass.
