@echo off
cd /d "%~dp0"
setlocal
set "PYTHONPATH=%~dp0..;%~dp0"
".venv\Scripts\python.exe" -X utf8 feedback.py
pause
