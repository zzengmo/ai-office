"""Local, single-user feedback viewer and SQLite repository."""
import json, secrets, sqlite3, webbrowser, threading
from pathlib import Path
from uuid import uuid4
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import closing
from backend import strategy,finance
from backend.finance.loop import Actual,error_record,export_pair
from backend.strategy.feedback import start,review,caller


ROOT=Path(__file__).resolve().parent
DB=ROOT/"feedback_local.sqlite3"
TOKEN=secrets.token_urlsafe(24)
lock=threading.Lock()


def encode(x):
    return json.dumps(x,ensure_ascii=False)


def connect(path=None):
    db=sqlite3.connect(path or DB,timeout=10)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, version INTEGER, state TEXT);
    CREATE TABLE IF NOT EXISTS records(id TEXT,version INTEGER,kind TEXT,body TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(id,version));
    CREATE TABLE IF NOT EXISTS actuals(id TEXT,month TEXT,body TEXT,PRIMARY KEY(id,month));
    """)
    return db


def run(p, *, path=None, on_save=None):
    op=p["op"]
    with closing(connect(path)) as db:
        if op=="list":
            return [dict(id=i,name=json.loads(s)["idea"],demo=json.loads(s)["demo"])
                    for i,s in db.execute("SELECT id,state FROM sessions ORDER BY rowid DESC")]
        if op in ("demo","live"):
            key=str(uuid4())
            demo=op=="demo"
            if demo:
                ctx=json.loads((ROOT/"sample.json").read_text(encoding="utf8"))["context"]
                ctx["project_id"]=key
                ctx["input"]["budget_krw"]=p.get("budget",1000000)
                strategy.analysis.context(ctx)
                base=json.loads((ROOT/"feedback_example.json").read_text(encoding="utf8"))
                s=start(ctx,base,None,True)
            else:
                ctx=p["context"]
                if not ctx.get("model_id") or ctx["model_id"]=="offline-example":
                    raise ValueError("실제 모델 ID가 필요합니다.")
                strategy.analysis.context(ctx)
                base=strategy.run(ctx)
                fin=finance.run({**ctx,"previous_results":{**ctx["previous_results"],"strategy":base}})
                s=start(ctx,base,fin,False,caller(ctx))
            s.update(id=key,version=1,pending=True)
            body=s["review"]
            with db:
                db.execute("INSERT INTO sessions VALUES(?,?,?)",(key,1,encode(s)))
                db.execute("INSERT INTO records(id,version,kind,body) VALUES(?,?,?,?)",(key,1,op,encode(body)))
        else:
            key=p["id"]
            entry=db.execute("SELECT state FROM sessions WHERE id=?",(key,)).fetchone()
            if not entry: raise ValueError("저장된 프로젝트가 없습니다.")
            s=json.loads(entry[0])
            if op!="get":
                if s["version"]!=p["version"]: raise ValueError("다른 작업이 저장되었습니다. 다시 열어 주세요.")
                actual=None
                if op=="approve":
                    if not s["pending"]: raise ValueError("이미 검토가 끝난 버전입니다.")
                    choice=p["choice"]
                    if choice not in ("before","final","keep"): raise ValueError("선택 오류")
                    if choice!="keep":
                        s["approved"]=s["review"][choice]
                    if not s["approved"]: raise ValueError("첫 계획을 선택해 주세요.")
                    s["pending"]=False
                    body=dict(choice=choice,approved=s["approved"])
                elif op=="actual":
                    if not s["approved"] or s["pending"]: raise ValueError("직전 계획을 먼저 확정하세요.")
                    a=Actual.model_validate(p["actual"])
                    if datetime.strptime(a.month,"%Y-%m").strftime("%Y-%m")!=a.month:
                        raise ValueError("월 형식을 확인하세요.")
                    history=[json.loads(x[0]) for x in db.execute("SELECT body FROM actuals WHERE id=? ORDER BY month",(key,))]
                    if history and a.month<=history[-1]["month"]: raise ValueError("기록된 마지막 달 이후의 실적만 입력하세요.")
                    actual=error_record(s["approved"],a)
                    s.update(pending=True)
                    def call(role,*args):
                        separate=role=="strategy" and "strategy_model" in s
                        return caller({"project_id":s["project_id"],
                            "model_id":s["strategy_model"] if separate else s["model"],
                            "reasoning_effort":s["strategy_effort"] if separate else s["effort"]})(role,*args)
                    body=s["review"]=review(s,history+[actual],call)
                else: raise ValueError("허용되지 않은 요청")
                s["version"]+=1
                with db:
                    if not db.execute("UPDATE sessions SET state=?,version=? WHERE id=? AND version=?",
                                      (encode(s),s["version"],key,p["version"])).rowcount: raise ValueError("버전 충돌")
                    if actual:
                        db.execute("INSERT INTO actuals VALUES(?,?,?)",(key,a.month,encode(actual)))
                    db.execute("INSERT INTO records(id,version,kind,body) VALUES(?,?,?,?)",(key,s["version"],op,encode(body)))
                    if on_save:
                        on_save(db,s,op)
        s["history"]=[dict(version=v,kind=k,body=json.loads(b),created=t) for v,k,b,t in db.execute(
            "SELECT version,kind,body,created FROM records WHERE id=? ORDER BY version",(key,))]
        if s["approved"]: s["export"]=export_pair(s["base"],s["approved"])
        return s


class Page(BaseHTTPRequestHandler):
    def answer(self,code,data,mime="application/json"):
        raw=data.encode()
        self.send_response(code)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def local(self):
        return self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if self.path!="/" or not self.local(): return self.answer(404,"{}")
        self.answer(200,(ROOT/"feedback.html").read_text(encoding="utf8").replace("__TOKEN__",TOKEN),"text/html")

    def do_POST(self):
        if not self.local() or self.path!="/api" or self.headers.get("X-Session")!=TOKEN:
            return self.answer(403,"{}")
        if not lock.acquire(False): return self.answer(409,encode({"error":"분석 중입니다."}))
        try:
            size=int(self.headers["Content-Length"])
            if not 0<size<=1000000: raise ValueError("입력이 너무 큽니다.")
            result=run(json.loads(self.rfile.read(size)))
            self.answer(200,encode(result))
        except Exception as e:
            msg=str(e) if type(e)==ValueError and len(str(e))<100 else "입력 형식, 모델 권한 또는 API 응답을 확인하세요."
            self.answer(400,encode({"error":type(e).__name__+" · "+msg}))
        finally:
            lock.release()


if __name__=="__main__":
    with ThreadingHTTPServer(("127.0.0.1",0),Page) as server:
        url=f"http://127.0.0.1:{server.server_port}/"
        print(url,flush=True)
        webbrowser.open(url)
        server.serve_forever()
