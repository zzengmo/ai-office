@echo off
setlocal
cd /d "%~dp0"
echo LIVE mode uses paid APIs. Press Ctrl+C to cancel.
pause
"AI_Jaemoo\.venv\Scripts\python.exe" -B -X utf8 launch.py --live --web
pause
