@echo off
cd /d "%~dp0"
python apm_monitor.py
if errorlevel 1 (
  echo.
  echo The APM monitor exited with an error. Press any key to close this window.
  pause >nul
)
