"""One-click operator demonstration with its own local shop database."""

from fastapi.responses import RedirectResponse

from backend.app import create_app
from backend.shared.database import PROJECT_ROOT
from .store import ensure


def create_shop_demo():
    site=create_app(db_path=PROJECT_ROOT/"backend"/"data"/"shop_trial"/"shop.db",live_mode=False)
    runner=site.state.runner
    with runner.database.connection() as db:
        row=db.execute("SELECT project_id FROM office_notes WHERE kind='shop_trial' LIMIT 1").fetchone()
    if row:
        shop_id=row[0]
    else:
        shop_id=runner.create_project("의류 쇼핑몰 창업할게")["project_id"]
        with runner.database.transaction() as db:
            db.execute("INSERT INTO office_notes VALUES(?, 'mode', ?)",(shop_id,'"DEMO"'))
            db.execute("INSERT INTO office_notes VALUES(?, 'shop_trial', 'true')",(shop_id,))
            ensure(db,shop_id,draft=True)
        runner.run_project(shop_id)

    @site.get("/demo-store",include_in_schema=False)
    def customer():
        return RedirectResponse(f"/projects/{shop_id}/shop")

    @site.get("/demo-manage",include_in_schema=False)
    def admin():
        return RedirectResponse(f"/projects/{shop_id}/shop/manage")

    return site
