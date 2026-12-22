@echo off
setlocal
cd /d "%~dp0"
set "shop_python=%CD%\AI_Jaemoo\.venv\Scripts\python.exe"
if not exist "%shop_python%" (
    echo AI OFFICE Python environment is missing.
    pause
    exit /b 1
)
"%shop_python%" -B -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8011/demo-manage', timeout=2).close()" >nul 2>nul
if not errorlevel 1 (
    start "" "http://127.0.0.1:8011/demo-manage"
    exit /b 0
)
start "AI OFFICE Shop" /min "%shop_python%" -B -X utf8 -m uvicorn --factory backend.commerce.demo:create_shop_demo --host 127.0.0.1 --port 8011
"%shop_python%" -B -c "import time, urllib.request; from urllib.error import URLError; exec('for i in range(48):\n try:\n  urllib.request.urlopen(\'http://127.0.0.1:8011/demo-manage\', timeout=1).close(); break\n except URLError:\n  time.sleep(0.25)\nelse:\n raise SystemExit(1)')"
if errorlevel 1 (
    echo The store server did not start on port 8011.
    pause
    exit /b 1
)
start "" "http://127.0.0.1:8011/demo-manage"
