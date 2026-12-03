@echo off
cd /d "%~dp0"
py -3 -X utf8 rallybook_connect.py --data "%LOCALAPPDATA%\RallybookPrivateWorkspace" --port 8765 --open-browser
pause
