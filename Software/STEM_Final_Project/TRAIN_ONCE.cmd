@echo off
setlocal
cd /d "%~dp0"
set "STEM_FORCE_TRAIN="
if "%~1"=="--force" set "STEM_FORCE_TRAIN=--force"
if defined STEM_FORCE_TRAIN goto train
py -3 first_time_training.py --check-only --output "%~dp0public_models"
if not errorlevel 1 exit /b 0
:train
set "STEM_TRAIN_PY=%LOCALAPPDATA%\STEMSetup\venv\Scripts\python.exe"
if exist "%STEM_TRAIN_PY%" goto deps
py -3 -m venv "%LOCALAPPDATA%\STEMSetup\venv"
if errorlevel 1 exit /b 1
:deps
"%STEM_TRAIN_PY%" -m pip install numpy
if errorlevel 1 exit /b 1
"%STEM_TRAIN_PY%" first_time_training.py --data "%LOCALAPPDATA%\STEMSetup\public_data" --output "%~dp0public_models" %STEM_FORCE_TRAIN%
exit /b %errorlevel%
