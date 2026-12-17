# Streamlit & Google Chrome Connection Diagnostics

**Application:** Environmental Contamination Exposure & Risk Assessment Calculator  
**Workspace:** `E:\EVS`  
**Diagnostic Date:** 2026-12-17  
**Final Application URL:** `http://127.0.0.1:8501`

---

## 1. Root Cause Analysis

1. **Primary Root Cause — Local Server Not Running:**
   - Initial server diagnostics (`Get-CimInstance Win32_Process` and `Get-NetTCPConnection -LocalPort 8501`) found **zero running Python/Streamlit/Uvicorn processes** and **no active TCP listener on port `8501`**.
   - Probing both `http://127.0.0.1:8501/_stcore/health` and `http://localhost:8501/_stcore/health` failed (`The operation has timed out`).
   - Because this application runs exclusively on the local machine rather than on the internet, active internet / mobile hotspot connectivity does not affect whether `http://127.0.0.1:8501` loads. If the `RUN_APP.bat` console window was closed or not launched in the current Windows session, Chrome cannot reload an existing tab.
2. **Loopback Interface & Configuration Alignment (`::1` vs `127.0.0.1` & WebSocket Settings):**
   - Windows DNS resolution for `localhost` returns IPv6 `::1` first and IPv4 `127.0.0.1` second, while Streamlit is bound strictly to `127.0.0.1` for localhost-only security. Using `http://127.0.0.1:8501` directly avoids IPv6 fallback delays.
   - Added explicit `headless = false`, `enableWebsocketCompression = false` (avoiding per-message loopback compression overhead), and `serverPort = 8501` to `.streamlit/config.toml` so Streamlit's effective configuration matches local Chrome execution cleanly.

---

## 2. Diagnostic Checks Performed & Findings

### Server & Port Diagnostics
- **Port `8501` Availability:** Free (no competing background application occupying port `8501`).
- **Process Behavior:** Launching `RUN_APP.bat` binds Uvicorn cleanly to `127.0.0.1:8501` (`Uvicorn server started on 127.0.0.1:8501`) and serves HTTP `200` on `/_stcore/health` and `/`.
- **Logs:** Zero unhandled exceptions, tracebacks, or startup errors in stdout/stderr when launched cleanly.

### Windows Network Diagnostics
- **DNS Resolution (`localhost`):** Resolves to `::1` (IPv6) and `127.0.0.1` (IPv4).
- **WinHTTP Proxy:** `Direct access (no proxy server).`
- **WinINet User Proxy:** `ProxyEnable : 0` (no interfering local proxy or PAC URL).
- **`hosts` File:** Clean for `localhost` and `127.0.0.1`.
- **Windows Firewall:** Domain, Private, and Public profiles remain enabled with default protections intact (not blocking `127.0.0.1` loopback traffic).

### Application Code Audit (`app.py`, `src/*.py`, `src/ui/*.py`)
- **`st.rerun()` Calls:** Audited all 6 `st.rerun()` call sites (`app.py:31` and `src/ui/pages.py:682, 791, 803, 810, 1099`); all are guarded behind explicit user button/form actions with zero infinite rerun loops.
- **External Network Dependencies:** Zero blocking external `requests`, `urllib`, or remote HTTP/HTTPS calls exist in the UI or calculation modules.
- **Calculation Engine & Data:** Untouched (`data\reference_values.json` intact; no stored data deleted).

---

## 3. Controlled Changes Made

1. **[`.streamlit/config.toml`](file:///E:/EVS/.streamlit/config.toml)**
   - Explicitly configured under `[server]`: `address = "127.0.0.1"`, `port = 8501`, `headless = false`, `enableCORS = true`, `enableXsrfProtection = true`, `enableWebsocketCompression = false`.
   - Explicitly configured under `[browser]`: `serverAddress = "127.0.0.1"`, `serverPort = 8501`, `gatherUsageStats = false`.
2. **[`RUN_APP.bat`](file:///E:/EVS/RUN_APP.bat)**
   - Updated the console startup instructions to clarify that the app runs offline locally (internet/mobile hotspot is unused) and that Chrome can load or reload `http://127.0.0.1:8501` only while the `RUN_APP.bat` console window remains open.

No changes were made to the scientific calculation engine, formulas, UI layout, or stored data files.

---

## 4. Verification Results (Executed After Final Edits)

| Verification Test | Result | Observed Output |
| :--- | :--- | :--- |
| Effective Config (`streamlit config show`) | **PASS** | `address = "127.0.0.1"`, `port = 8501`, `headless = false`, `enableWebsocketCompression = false`, `enableCORS = true`, `enableXsrfProtection = true`, `serverAddress = "127.0.0.1"`, `serverPort = 8501`, `gatherUsageStats = false` |
| HTTP Endpoints (`/_stcore/health`, `/`) | **PASS** | Both returned `HTTP 200` on `http://127.0.0.1:8501` |
| Raw WebSocket (`ws://127.0.0.1:8501/_stcore/stream`) | **PASS** | Handshake succeeded (`OPEN`) |
| Google Chrome Initial Load (Headless CDP) | **PASS** | `ws_status=[101]`, `err_events=[]`, rendered `'Skip to main content\nEnvironmental Risk Monitor...'` |
| Google Chrome Normal Reload (`Page.reload`) | **PASS** | `ws_status=[101]`, `err_events=[]`, full DOM re-rendered cleanly |
| Google Chrome Hard Reload (`ignoreCache=True`) | **PASS** | `ws_status=[101]`, `err_events=[]`, full DOM re-rendered cleanly |
| Full Automated Test Suite (`pytest -v -p no:cacheprovider`) | **PASS** | **26 passed in 10.69s** (0 failures, 0 skips) |

---

## 5. How to Reliably Open & Reload in Google Chrome

1. Double-click **`RUN_APP.bat`** in `E:\EVS` before opening or reloading the calculator in Google Chrome.
2. Always use **`http://127.0.0.1:8501`** (the URL opened automatically by `RUN_APP.bat`).
3. Keep the `RUN_APP.bat` terminal window open during your session; Chrome reloads (`Ctrl+R` / `F5` / `Ctrl+Shift+R`) will work reliably regardless of internet or mobile hotspot status.
4. When finished, press **`Ctrl+C`** in the `RUN_APP.bat` window to shut down cleanly.

---

## 6. Remaining Considerations

- The application intentionally does not install itself as a persistent background Windows service so that local port `8501` stays closed when not in use and shutdown stays explicit. Therefore, Chrome cannot reload `http://127.0.0.1:8501` after the `RUN_APP.bat` console window is closed until you launch `RUN_APP.bat` again.
