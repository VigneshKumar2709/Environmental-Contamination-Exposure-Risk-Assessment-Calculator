# Deployment Guide — Environmental Contamination Exposure & Risk Assessment Calculator

This guide explains how to install, verify, and deploy the **Environmental Contamination Exposure & Risk Assessment Calculator** across Windows, macOS, Linux, Docker containers, or cloud hosting environments.

---

## 1. Framework & System Requirements

- **Application Framework:** Streamlit (`app.py`)
- **Language & Runtime:** Python 3.10+ (pure Python calculation engine, zero external AI/cloud APIs)
- **Core Dependencies (`requirements.txt`):**
  - `streamlit>=1.35.0,<2.0.0` — Web interface
  - `pandas>=2.2.0,<4.0.0` — Tabular data processing
  - `openpyxl>=3.1.0,<4.0.0` — Multi-sheet Excel exports
  - `reportlab>=4.1.0,<6.0.0` — Structured PDF report generation
  - `plotly>=5.22.0,<8.0.0` — Interactive data visualizations
  - `pytest>=8.0.0,<10.0.0` — Automated verification test suite
- **Local Data Assets:**
  - `data/reference_values.json` — Bundled scientific toxicity reference table (required)
  - `data/assessments.json` — Created automatically on first saved assessment (excluded from git via `.gitignore`)
  - `.streamlit/config.toml` — Preconfigured light theme and disabled telemetry (`gatherUsageStats = false`)

---

## 2. Portable Local Installation (Any Computer)

All Python modules resolve paths relative to the repository root via `pathlib.Path(__file__).resolve()`, so the project runs cleanly from any directory on Windows, macOS, or Linux.

### Windows (PowerShell)

```powershell
cd path\to\EVS
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

> **Note:** If PowerShell restricts script activation (`Activate.ps1`), either run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` or invoke executables directly without activating:
> `.\.venv\Scripts\python.exe -m streamlit run app.py`

### macOS / Linux

```bash
cd /path/to/EVS
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

### Verification Check

Run the automated test suite after installing dependencies:

```bash
pytest -v
```

---

## 3. Evaluation of Deployment Options

| Deployment Option | Suitability | Persistence of `data/assessments.json` | Notes |
| :--- | :--- | :--- | :--- |
| **Local Workstation (`venv`)** | **Recommended** for academic evaluation & offline use | Full local disk persistence | Zero setup overhead; works completely offline. |
| **Docker Container (`Dockerfile`)** | **Recommended** for reproducible cross-platform or server hosting | Persistent when mounting `/app/data` volume | Isolated runtime; includes non-root user and healthcheck. |
| **Trusted LAN Academic Demo** | Suitable for live classroom/lab projector & student laptops | Full local disk persistence on host machine | Bind `--server.address 0.0.0.0`; trusted networks only (no built-in auth). |
| **Streamlit Community Cloud** | Suitable for public read/demo links without local installs | **Ephemeral** (resets when container sleeps or restarts) | Requires no secrets or `.env`; advise users to export PDF/Excel reports immediately. |

---

## 4. Docker Deployment

A ready-to-use `Dockerfile` and `.dockerignore` are included in the repository root.

### Build the Image

```bash
docker build -t evs-risk-calculator .
```

### Run the Container (With Persistent Assessment Storage)

Mount a local directory or named Docker volume to `/app/data` if you want saved assessments to persist across container restarts, ensuring `reference_values.json` remains available (or copy `data/reference_values.json` into the mounted folder first):

**Quick ephemeral run (uses bundled `data/reference_values.json` inside the image):**
```bash
docker run -d --name evs-app -p 8501:8501 evs-risk-calculator
```

**Persistent run (with named volume or host bind mount containing `reference_values.json`):**
```bash
docker run -d --name evs-app -p 8501:8501 -v evs_data:/app/data evs-risk-calculator
```

Open `http://localhost:8501` in your browser. Health check endpoint: `http://localhost:8501/_stcore/health`.

---

## 5. Streamlit Community Cloud Deployment

Because the application uses no external APIs, databases, or secrets:

1. Push the repository (respecting `.gitignore`, which excludes `.venv/`, caches, secrets, and local `data/assessments*.json` files) to GitHub.
2. Connect the repository in Streamlit Community Cloud with:
   - **Main file path:** `app.py`
   - **Python version:** `3.11` or `3.12` (recommended)
   - **Requirements file:** `requirements.txt`
   - **Secrets:** None required.
3. **Important Limitation:** Streamlit Community Cloud uses an ephemeral filesystem. Saved assessments in `data/assessments.json` will be cleared whenever the hosted container restarts or goes idle. Remind evaluators to download **PDF** or **Excel** reports during their session.

---

## 6. Local Network (LAN) Classroom Demonstration

To let evaluators on the same local Wi-Fi/LAN access an instance running on your laptop:

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
```

Share `http://<your-local-ip>:8501` on trusted networks only, as the MVP does not implement user authentication.

---

## 7. Security & Hygiene Checklist Before Sharing

- Verify `.gitignore` is intact so `.venv/`, `__pycache__/`, `.pytest_cache/`, `.env`, `.streamlit/secrets.toml`, and personal `data/assessments*.json` files are excluded.
- Confirm `data/reference_values.json` is present before packaging or building Docker images.
- Do not add API keys or private credentials to `.streamlit/config.toml` or repository files.

---

## 8. Troubleshooting

- **Port `8501` already in use:** Start Streamlit on another port: `streamlit run app.py --server.port 8502`.
- **`ModuleNotFoundError` when running `streamlit`:** Ensure you invoked the virtual environment's Python/Streamlit (`python -m streamlit run app.py`).
- **Missing `reference_values.json` error:** Verify the `data/reference_values.json` file was included when copying or cloning the project folder.
