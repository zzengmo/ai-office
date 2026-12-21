"""Project-local audit data, independent of the team's strict result schemas."""
import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

_current = ContextVar("trace", default=None)


@contextmanager
def recording(database, project, role, previous):
    state = {"inputs": previous, "queries": [], "sources": {}}

    def save():
        with database.transaction() as db:
            db.execute("INSERT OR REPLACE INTO office_notes VALUES (?,?,?)",
                       (project, role, json.dumps(state, ensure_ascii=False)))
    token = _current.set((state, save))
    try:
        save()
        yield
    finally:
        _current.reset(token)


def note(**items):
    if ctx := _current.get():
        ctx[0].update(items)
        ctx[1]()


def search(client, query, *args, **kwargs):
    ctx = _current.get()
    if not ctx:
        return client(query, *args, **kwargs)
    state, save = ctx
    job = dict(query=query, status="검색 중")
    state["queries"].append(job)
    save()
    try:
        rows = client(query, *args, **kwargs)
        job.update(status="응답", count=len(rows), at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        for row in rows:
            if isinstance(row, dict):
                row["_query"] = query
                row["_at"] = job["at"]
        return rows
    except Exception:
        job.update(status="실패")
        raise
    finally:
        save()


def source(code, row, title, excerpt):
    if ctx := _current.get():
        ctx[0]["sources"][code] = dict(source_id=code, url=row["url"].strip(), title=title,
            evidence=excerpt, retrieved_at=row.get("_at"), query=row.get("_query"),
            published=row.get("published_date"))
        ctx[1]()


def validate(data, previous):
    if not (ctx := _current.get()):
        return
    known = set(ctx[0]["sources"])
    for result in [*previous.values(), {"data":data if isinstance(data,dict) else {}}]:
        known.update(s["source_id"] for s in result["data"].get("sources", []))
    if isinstance(data, dict):
        for risk in data.get("risks", []):
            if set(risk.get("source_ids", [])) - known:
                raise ValueError("미등록 위험 출처가 있습니다.")
    def inspect(item):
        if isinstance(item, dict):
            for k,v in item.items():
                if k not in ("sources","url","evidence"):
                    inspect(v)
        elif isinstance(item, list):
            for v in item:
                inspect(v)
        elif isinstance(item, str):
            missing = set(re.findall(r"\[([DSTFM]\d+)\]",item)) - known
            if missing:
                raise ValueError("미등록 인용 " + ", ".join(sorted(missing)))
    inspect(data)

