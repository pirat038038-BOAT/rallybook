@echo off
setlocal
cd /d "%~dp0"
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js 22 LTS is required. Install it once, then run this file again.
  pause
  exit /b 1
)
node -e "if (+process.versions.node.split('.')[0] < 22) process.exit(1)"
if errorlevel 1 (
  echo Node.js 22 or newer is required.
  pause
  exit /b 1
)
echo Rallybook Private Account Database - Offline
echo Open http://127.0.0.1:8767/login in your browser after the server starts.
echo Use the temporary access code printed below. Keep this window open.
node scripts/local-vault-gate.cjs
pause
