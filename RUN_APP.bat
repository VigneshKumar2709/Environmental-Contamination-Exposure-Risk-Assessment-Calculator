@echo off
setlocal EnableExtensions
title Environmental Contamination Exposure ^& Risk Assessment Calculator

REM Automatically identify project root directory from launcher location
cd /d "%~dp0"
set "PROJECT_DIR=%CD%"

echo ============================================================================
echo   Environmental Contamination Exposure ^& Risk Assessment Calculator
echo   Localhost Mode: http://127.0.0.1:8501
echo ============================================================================
echo.

if not exist "%PROJECT_DIR%\app.py" (
    echo [ERROR] app.py was not found in "%PROJECT_DIR%".
    echo Ensure RUN_APP.bat remains inside the project root folder.
    echo.
    pause
    exit /b 1
)

REM Ensure dedicated local data and reports directories exist without altering existing records
if not exist "%PROJECT_DIR%\data" mkdir "%PROJECT_DIR%\data"
if not exist "%PROJECT_DIR%\reports" mkdir "%PROJECT_DIR%\reports"

if not exist "%PROJECT_DIR%\.venv\Scripts\activate.bat" (
    echo [ERROR] Python virtual environment not found at "%PROJECT_DIR%\.venv".
    echo.
    echo Run these setup commands in PowerShell from "%PROJECT_DIR%":
    echo   python -m venv .venv
    echo   .\.venv\Scripts\Activate.ps1
    echo   pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

echo [1/3] Activating Python virtual environment...
call "%PROJECT_DIR%\.venv\Scripts\activate.bat"
if errorlevel 1 (
    echo [ERROR] Failed to activate the virtual environment at "%PROJECT_DIR%\.venv".
    echo.
    pause
    exit /b 1
)

if not exist "%PROJECT_DIR%\.venv\Scripts\python.exe" (
    echo [ERROR] Python executable was not found in "%PROJECT_DIR%\.venv\Scripts\python.exe".
    echo.
    pause
    exit /b 1
)

echo [2/3] Checking required Python dependencies...
"%PROJECT_DIR%\.venv\Scripts\python.exe" -c "import streamlit, pandas, openpyxl, reportlab, plotly" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Missing or broken Python dependencies in .venv.
    echo Run: "%PROJECT_DIR%\.venv\Scripts\pip.exe" install -r requirements.txt
    echo.
    pause
    exit /b 1
)

REM If this application is already serving on 127.0.0.1:8501, open the browser instead of failing
"%PROJECT_DIR%\.venv\Scripts\python.exe" -c "import sys, urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=1.5); sys.exit(0 if r.status == 200 else 1)" >nul 2>&1
if %errorlevel%==0 (
    echo [3/3] Application is already running at http://127.0.0.1:8501.
    if /I not "%EVS_NO_BROWSER%"=="1" (
        echo Opening http://127.0.0.1:8501 in your default browser...
        start "" "http://127.0.0.1:8501"
    )
    exit /b 0
)

REM Check whether another process is occupying 127.0.0.1:8501
"%PROJECT_DIR%\.venv\Scripts\python.exe" -c "import socket, sys; s = socket.socket(); rc = s.connect_ex(('127.0.0.1', 8501)); s.close(); sys.exit(1 if rc == 0 else 0)" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Port 8501 on 127.0.0.1 is already in use by another application.
    echo Close the other process using port 8501 and run RUN_APP.bat again.
    echo.
    pause
    exit /b 1
)

echo [3/3] Starting Streamlit server on http://127.0.0.1:8501 ...
echo.
echo   Safe Shutdown Instructions:
echo   - Keep this window open while using the calculator in Google Chrome.
echo   - This app runs locally offline ^(internet/hotspot is not used^);
echo     Chrome can only load/reload http://127.0.0.1:8501 while this window runs.
echo   - Press Ctrl+C in this window ^(or close it cleanly^) when done.
echo   - Existing assessments are saved automatically in data\assessments.json.
echo.

set "HEADLESS_FLAG=--server.headless false"
if /I "%EVS_NO_BROWSER%"=="1" set "HEADLESS_FLAG=--server.headless true"

"%PROJECT_DIR%\.venv\Scripts\python.exe" -m streamlit run "%PROJECT_DIR%\app.py" --server.address 127.0.0.1 --server.port 8501 --browser.serverAddress 127.0.0.1 --server.showEmailPrompt false %HEADLESS_FLAG%
set "APP_EXIT=%errorlevel%"

if not "%APP_EXIT%"=="0" (
    echo.
    echo [ERROR] Streamlit exited unexpectedly with error code %APP_EXIT%.
    echo Check the output above for troubleshooting details.
    echo.
    pause
    exit /b %APP_EXIT%
)

echo.
echo Application shut down cleanly.
exit /b 0
