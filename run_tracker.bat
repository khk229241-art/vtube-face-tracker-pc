@echo off
setlocal EnableExtensions
title VTuber Face Tracker PC
cd /d "%~dp0"

echo ==============================================================
echo   VTuber Face Tracker PC  v1.0.0  -  run_tracker.bat
echo   Step 1: check Python / Step 2: install packages / Step 3: run
echo ==============================================================
echo.

rem ---- 1) Find Python 3.10+ -------------------------------------
set "PY_CMD="
where py >nul 2>nul
if not errorlevel 1 set "PY_CMD=py -3"
if not defined PY_CMD (
  where python >nul 2>nul
  if not errorlevel 1 set "PY_CMD=python"
)
if not defined PY_CMD (
  echo [ERROR] Python was not found.
  echo         Install Python 3.10 or newer: https://www.python.org/downloads/windows/
  echo         IMPORTANT: tick "Add python.exe to PATH" during install.
  echo.
  pause
  exit /b 1
)
%PY_CMD% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python 3.10 or newer is required.
  %PY_CMD% --version
  echo         Download: https://www.python.org/downloads/windows/
  pause
  exit /b 1
)

rem ---- 2) Create virtual environment .venv ----------------------
if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Creating virtual environment .venv ...
  %PY_CMD% -m venv .venv
  if errorlevel 1 (
    echo [ERROR] Could not create .venv
    pause
    exit /b 1
  )
)
call ".venv\Scripts\activate.bat"

rem ---- 3) Install dependencies (first run only) -----------------
if not exist ".venv\.deps_ok" (
  echo [2/3] Installing required packages ^(first run only, needs internet^) ...
  python -m pip install --upgrade pip
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo [ERROR] pip install failed. Check your internet connection and run again.
    pause
    exit /b 1
  )
  echo ok>".venv\.deps_ok"
)

rem ---- 4) Model file check --------------------------------------
if not exist "models\face_landmarker.task" (
  echo.
  echo [NOTICE] Model file not found: models\face_landmarker.task
  echo          Run download_models.bat first ^(about 4 MB^).
  echo          The GUI still opens - you can test with the "mock" engine.
  echo.
)

rem ---- 5) Start GUI ---------------------------------------------
echo [3/3] Starting VTuber Face Tracker ...
python app.py %*
set "EXITCODE=%ERRORLEVEL%"
if not "%EXITCODE%"=="0" (
  echo.
  echo [INFO] app.py exited with code %EXITCODE%.
  pause
)
endlocal
exit /b %EXITCODE%
