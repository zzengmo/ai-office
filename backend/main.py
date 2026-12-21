import os
from dotenv import load_dotenv
from .config import ROOT,load_api_keys
from .app import create_app
from .team import attach
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

load_dotenv(ROOT/".env",override=False)
offline=os.getenv("AI_OFFICE_DEMO_MODE","1").lower() not in ("0","false","no")
if not offline:load_api_keys()
app=create_app(db_path=os.getenv("AI_OFFICE_DB_PATH") or ROOT/"backend"/"data"/("office_demo.db" if offline else "ai_office.db"))
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver"])
from fastapi.staticfiles import StaticFiles
from . import news
news.setup(app)
app.mount("/ui",StaticFiles(directory=ROOT/"backend"/"ui"),name="ui")
attach(app,offline)
@app.get("/")
def dashboard():
    return FileResponse(ROOT/"backend"/"office.html",headers={"Cache-Control":"no-store"})
