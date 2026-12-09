@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Python environment not found - starting installer...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
  if errorlevel 1 pause
  exit /b 1
)
"%PY%" "%~dp0studio_app.py"
if errorlevel 1 pause