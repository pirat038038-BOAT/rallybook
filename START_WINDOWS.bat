@echo off
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
  py -3 serve_offline.py
) else (
  python serve_offline.py
)
pause
