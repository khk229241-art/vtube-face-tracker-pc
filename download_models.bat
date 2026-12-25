@echo off
setlocal EnableExtensions
title VTuber Face Tracker PC - download_models.bat
cd /d "%~dp0"

echo ==============================================================
echo   VTuber Face Tracker PC  v1.0.0  -  download_models.bat
echo   Downloads the official MediaPipe face_landmarker.task model
echo ==============================================================
echo.

if not exist "models" mkdir "models"
set "MODEL_URL=https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
set "MODEL_DST=models\face_landmarker.task"

if exist "%MODEL_DST%" goto :model_ok

echo [1/1] Downloading face_landmarker.task ^(about 3.6 MB^) ...
where curl >nul 2>nul
if errorlevel 1 goto :dl_ps
curl -L --fail --retry 2 -o "%MODEL_DST%.part" "%MODEL_URL%"
goto :dl_check
:dl_ps
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri '%MODEL_URL%' -OutFile '%MODEL_DST%.part'"
:dl_check
if not exist "%MODEL_DST%.part" goto :dl_fail
move /y "%MODEL_DST%.part" "%MODEL_DST%" >nul
echo [OK] Saved: %MODEL_DST%
goto :after_model
:dl_fail
echo [ERROR] Download failed. Check internet, or download manually:
echo         %MODEL_URL%
echo         Save it as: models\face_landmarker.task
echo.
pause
exit /b 1
:model_ok
echo [SKIP] models\face_landmarker.task already exists.
:after_model

echo.
echo ---- Optional: google/GNM GLR edge_xxs (LiteRT, about 33 MB) ----
echo   GNM GLR edge_xxs outputs 729 2D landmarks only ^(no blendshapes^).
echo   The MediaPipe engine is recommended for real-time CPU use.
echo   To download the optional GNM files, run:  download_models.bat gnm
echo   Docs        : https://google.github.io/GNM/prediction/
echo   Hugging Face: https://huggingface.co/google/glr-v4
echo.

if /i not "%~1"=="gnm" goto :done
set "GNM_DIR=models\gnm\v4_0\tflite\glr_head_small"
if not exist "%GNM_DIR%" mkdir "%GNM_DIR%"
echo [GNM] Downloading model.tflite and metadata.json ...
where curl >nul 2>nul
if errorlevel 1 goto :gnm_ps
curl -L --fail --retry 2 -o "%GNM_DIR%\model.tflite" "https://huggingface.co/google/glr-v4/resolve/main/v4_0/tflite/glr_head_small/model.tflite"
curl -L --fail --retry 2 -o "%GNM_DIR%\metadata.json" "https://huggingface.co/google/glr-v4/resolve/main/v4_0/tflite/glr_head_small/metadata.json"
goto :gnm_done
:gnm_ps
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri 'https://huggingface.co/google/glr-v4/resolve/main/v4_0/tflite/glr_head_small/model.tflite' -OutFile '%GNM_DIR%\model.tflite'; Invoke-WebRequest -Uri 'https://huggingface.co/google/glr-v4/resolve/main/v4_0/tflite/glr_head_small/metadata.json' -OutFile '%GNM_DIR%\metadata.json'"
:gnm_done
echo [GNM] Done. Optional runtime: pip install ai-edge-litert
echo.
:done
echo All done. Next step: run run_tracker.bat
echo.
pause
endlocal
exit /b 0
