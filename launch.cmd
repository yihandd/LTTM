@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" goto setup
"%PY%" "%~dp0studio_app.py"
if errorlevel 1 goto failed
exit /b 0

:setup
echo Python environment not found - starting installer...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
if errorlevel 1 goto failed
exit /b 0

:failed
pause
exit /b 1