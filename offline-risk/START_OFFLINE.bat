@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
where py >nul 2>&1
if errorlevel 1 (
  python studio_server.py
) else (
  py -3 studio_server.py
)
if errorlevel 1 (
  echo Check Python 3.10+, Node.js 22+, the extracted folder, and port 8769.
  pause
)
