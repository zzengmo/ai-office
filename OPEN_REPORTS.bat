@echo off
setlocal
cd /d "%~dp0"
"AI_Jaemoo\.venv\Scripts\python.exe" -B -X utf8 -c "import http.client,json,sys;c=http.client.HTTPConnection('127.0.0.1',8000,timeout=2);c.request('GET','/models');d=json.load(c.getresponse());sys.exit(0 if d.get('mode') in ['demo','live'] and 'roles' in d else 1)" 2>nul
if errorlevel 1 (
  call START_WEB.bat
) else (
  start "" "http://127.0.0.1:8000/"
)
