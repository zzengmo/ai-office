"""Build a local, non-transactional prototype from approved project data."""
import json
import re
from pathlib import Path


def short(value, limit):
    text = " ".join(re.sub(r"\[[DSTF]\d+\]", "", value or "").split())
    return text if len(text) <= limit else text[:limit-1].rstrip() + "…"


def build(connection, project_id):
    project = connection.execute("SELECT selected_idea,target_customer FROM projects WHERE project_id=?",
                                 (project_id,)).fetchone()
    results = {r[0]:json.loads(r[1]) for r in connection.execute(
        """SELECT task_key,data_json FROM tasks JOIN results USING(task_id)
           WHERE project_id=? AND task_key IN ('research','strategy','finance','marketing','report')""",
        (project_id,))}
    research, strategy = results.get("research",{}), results.get("strategy",{})
    name = project["selected_idea"] or research.get("business_name") or "새 서비스"
    kind = "features"
    for pattern, label in [(r"면접|interview", "interview"), (r"예약|상담|레슨|클래스|대관","booking"),
                           (r"쇼핑|스토어|배송|구매|판매|구독|커머스|쇼핑몰","shop")]:
        if re.search(pattern,name,re.I):
            kind=label
            break
    rules = connection.execute(
        "SELECT json_extract(payload,'$.details.game_rules') FROM office_notes WHERE project_id=? AND kind='strategy'",
        (project_id,),
    ).fetchone()
    proposed = json.loads(rules[0]) if rules and rules[0] else {}
    features = [short(f,54) for f in strategy.get("mvp_features",[]) if f.strip()][:4]
    return dict(topic=name, proposed=proposed,
                source_ids=sorted(set(strategy.get("source_ids",[])+results.get("marketing",{}).get("source_ids",[]))),kind=kind, name=short(name,52), audience=short(project["target_customer"],48),
                pitch=short(results.get("marketing",{}).get("brand_message") or
                            strategy.get("value_proposition") or research.get("solution"),100),
                features=features or [short(research.get("solution") or name,54)],
                price=results.get("finance",{}).get("price_krw"),
                mode=json.loads(row[0]) if (row:=connection.execute(
                    "SELECT payload FROM office_notes WHERE project_id=? AND kind='mode'",(project_id,)).fetchone()) else "기존 자료")


def render(model):
    templates = {"bakery": "bakery.html", "collection": "collection.html", "dodge": "dodge.html"}
    template = Path(__file__).with_name(templates.get(model["kind"], "prototype.html")).read_text(encoding="utf8")
    return template.replace("__PROJECT__",json.dumps(model,ensure_ascii=False).replace("<",r"\u003c"))
