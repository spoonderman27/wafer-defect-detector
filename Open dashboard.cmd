@echo off
title Wafer defect detector
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The Python environment is missing. Open README.md and follow "How to run it".
  echo.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scripts\open_dashboard.py %*
if errorlevel 1 (
  echo.
  pause
)
