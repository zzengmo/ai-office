"""Launch the bundled Godot client and its loopback API."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import ProxyHandler, build_opener
import webbrowser

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8000"
ENGINE = ROOT / "engine" / "Godot_v4.8-stable_win64.exe"
PROJECT = ROOT / "ai-office-main"


def open_reports():
    client = build_opener(ProxyHandler({}))
    try:
        with client.open(URL + "/projects?limit=50", timeout=3) as response:
            projects = json.load(response)["projects"]
    except (URLError, OSError, ValueError, KeyError):
        return False

    completed = next((item for item in projects if item["status"] == "completed"), None)
    if completed:
        project_id = quote(completed["project_id"], safe="")
        webbrowser.open(f"{URL}/projects/{project_id}/desk")
    else:
        webbrowser.open(URL + "/")
    return True


def open_ui(server, godot, reports):
    for _ in range(300):
        if server.started:
            if godot:
                subprocess.Popen([str(ENGINE), "--path", str(PROJECT), "--", "--office-local"])
            elif not reports or not open_reports():
                webbrowser.open(URL + "/")
            return
        time.sleep(0.1)


def load_server(live):
    os.environ["AI_OFFICE_DEMO_MODE"] = "0" if live else "1"
    if not live:
        os.environ.setdefault("AI_OFFICE_DB_PATH", str(ROOT / "backend" / "data" / "office_demo.db"))
    import uvicorn
    from backend.main import app
    return app, uvicorn


def main():
    os.chdir(ROOT)
    args = sys.argv[1:]
    live = "--live" in args
    reports = "--reports" in args
    show = "--server" not in args
    godot = show and not reports and "--web" not in args and ENGINE.is_file()

    if reports and open_reports():
        return
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", 8000)) == 0:
            sys.exit("8000 포트가 사용 중입니다. 기존 실행 창을 종료한 뒤 다시 시작하세요.")

    app, uvicorn = load_server(live)

    print("AI OFFICE", "live" if live else "demo", URL, flush=True)
    if godot and not (PROJECT / ".godot" / "imported").is_dir():
        print("첫 실행 준비 중입니다.", flush=True)
        subprocess.run([str(ENGINE), "--headless", "--path", str(PROJECT), "--import"], check=True)

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8000, access_log=False))
    if show:
        threading.Thread(target=open_ui, args=(server, godot, reports), daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
else:
    # The desktop executable imports both names and supervises the demo process.
    app, uvicorn = load_server(False)
    # The desktop supervisor expects the root server to start in demo mode.
    # The user chooses LIVE explicitly in Godot, before any paid request.
    if os.getenv("OPENAI_API_KEY") and os.getenv("TAVILY_API_KEY"):
        from backend.app import create_app
        from backend.main import live_handlers

        data_dir = app.state.database.path.parent
        live_path = data_dir / "ai_office.db"
        if live_path != app.state.database.path:
            app.state.live_app = create_app(handlers=live_handlers(), db_path=live_path, live_mode=True)
            app.mount("/live", app.state.live_app)
