"""Run from the team root with AI_Jaemoo/.venv."""
import os,sys,time,subprocess,webbrowser,threading,socket
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ["AI_OFFICE_DEMO_MODE"]="0" if "--live" in sys.argv else "1"
import uvicorn
from backend.main import app
url="http://127.0.0.1:8000"
engine=ROOT/"engine"/"Godot_v4.8-stable_win64.exe"
project=ROOT/"ai-office-main"
show="--server" not in sys.argv
godot=show and "--web" not in sys.argv and engine.exists()

def open_ui():
    for _ in range(300):
        if server.started:
            if godot:
                subprocess.Popen([str(engine),"--path",str(project),"--","--office-local"])
            else:
                webbrowser.open(url)
            return
        time.sleep(.1)

if __name__=="__main__":
    print("AI OFFICE",app.state.mode,url,flush=True)
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1",8000))==0:
            sys.exit("8000 포트가 사용 중입니다. 기존 실행 창을 종료한 뒤 다시 시작하세요.")
    if godot and not (project/".godot"/"imported").exists():
        print("첫 실행 준비 중입니다.",flush=True)
        subprocess.run([str(engine),"--headless","--path",str(project),"--import"],check=True)
    server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8000,access_log=False))
    if show:threading.Thread(target=open_ui,daemon=True).start()
    server.run()
