@echo off
setlocal EnableExtensions
title VTuber Face Tracker PC - update_tracker.bat
cd /d "%~dp0"

echo ==============================================================
echo   VTuber Face Tracker PC  v1.0.0  -  update_tracker.bat
echo   Safe updater: config.json, avatars\, logs\, models\, *.vrm,
echo   *.png and *.json are NEVER overwritten or deleted.
echo ==============================================================
echo.

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not "%PY%"=="python" goto :py_ready
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
:py_ready

echo [1/2] Checking the latest GitHub Release ^(dry-run - no files changed^) ...
%PY% app.py --update-check
if errorlevel 1 (
  echo.
  echo [INFO] Update check failed, or there is nothing to update.
  pause
  exit /b 1
)
echo.
choice /C YN /M "Apply this update now? Protected files are never touched"
if errorlevel 2 goto :cancelled

echo.
echo [2/2] Applying update ...
%PY% app.py --update-apply
if errorlevel 1 (
  echo [ERROR] Update failed. Changed files were rolled back automatically.
  pause
  exit /b 1
)
echo.
echo [OK] Update finished. Restart run_tracker.bat.
pause
endlocal
exit /b 0

:cancelled
echo.
echo Cancelled. Nothing was changed.
pause
endlocal
exit /b 0
