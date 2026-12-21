@echo off
setlocal
cd /d "%~dp0"
"AI_Jaemoo\.venv\Scripts\python.exe" -B -X utf8 launch.py --reports
if errorlevel 1 pause
