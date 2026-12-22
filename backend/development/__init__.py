"""Build a local, non-transactional prototype from approved project data."""
from html import escape
import json
import re
from pathlib import Path


def short(value, limit):
    text = " ".join(re.sub(r"\[[DSTF]\d+\]", "", value or "").split())
    return text if len(text) <= limit else text[:limit-1].rstrip() + "…"


def build(connection, project_id):
    project = connection.execute("SELECT selected_idea,target_customer,prompt FROM projects WHERE project_id=?",
                                 (project_id,)).fetchone()
    results = {r[0]:json.loads(r[1]) for r in connection.execute(
        """SELECT task_key,data_json FROM tasks JOIN results USING(task_id)
           WHERE project_id=? AND task_key IN ('research','strategy','finance','marketing','report')""",
        (project_id,))}
    research, strategy = results.get("research",{}), results.get("strategy",{})
    name = project["selected_idea"] or research.get("business_name") or "새 서비스"
    kind = "workspace"
    rules = connection.execute(
        "SELECT json_extract(payload,'$.details.game_rules') FROM office_notes WHERE project_id=? AND kind='strategy'",
        (project_id,),
    ).fetchone()
    proposed = json.loads(rules[0]) if rules and rules[0] else {}
    features = [short(f,54) for f in strategy.get("mvp_features",[]) if f.strip()][:4]
    return dict(topic=name, original=project["prompt"], proposed=proposed, sources=research.get("sources",[]),
                source_ids=sorted(set(strategy.get("source_ids",[])+results.get("marketing",{}).get("source_ids",[]))),kind=kind, name=short(name,52), audience=short(project["target_customer"],48),
                pitch=short(results.get("marketing",{}).get("brand_message") or
                            strategy.get("value_proposition") or research.get("solution"),100),
                features=features or [short(research.get("solution") or name,54)],
                price=results.get("finance",{}).get("price_krw"),
                mode=json.loads(row[0]) if (row:=connection.execute(
                    "SELECT payload FROM office_notes WHERE project_id=? AND kind='mode'",(project_id,)).fetchone()) else "기존 자료")


def render(model):
    templates = {key: key+".html" for key in ("idle", "bakery", "collection", "dodge", "runner", "apparel", "workspace", "quiz", "portfolio")}
    template = Path(__file__).with_name(templates.get(model["kind"], "prototype.html")).read_text(encoding="utf8")
    public=model
    if model["kind"] in ("idle","runner","apparel","workspace","quiz","portfolio"):
        public={key:model[key] for key in ("brand","storage","spec","rules","products","headline","intro","services","visuals") if key in model}
    template=template.replace("__PROJECT__",json.dumps(public,ensure_ascii=False).replace("<",r"\u003c"))
    if model.get("link"):
        link=model["link"]
        button=('<div style="text-align:center;margin:24px auto"><a id="outbound" style="display:inline-block;'
                'font:600 15px system-ui;padding:12px 20px;background:#24645f;color:white;border-radius:12px"'
                ' target="_blank" rel="noopener noreferrer sponsored" href="'+escape(link["url"])+'">'+escape(link["label"])+' ↗</a></div>')
        slot="</main>"
        template=template.replace(slot,slot+button if model["kind"] not in ("runner","quiz","portfolio","workspace","bakery","dodge","collection") else button+slot,1)
    return template
