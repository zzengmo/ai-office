"""업종별 조사 요청과 재무 단계의 독립 검색. DB에는 쓰지 않는다."""
import json
from backend import trace
import os
import re
from backend.config import load_api_keys
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError

def tavily(query):
    load_api_keys()
    key = os.getenv("TAVILY_API_KEY", "").strip()
    if not key:
        raise RuntimeError("TAVILY_API_KEY 미설정")
    req = Request("https://api.tavily.com/search", headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"},
        data=json.dumps(dict(query=query, search_depth="basic", max_results=3,
                             include_answer=False, include_raw_content=False)).encode())
    try:
        with urlopen(req, timeout=10) as response:
            rows = json.load(response)["results"]
        if not isinstance(rows, list):
            raise ValueError
        return rows
    except HTTPError as exc:
        raise RuntimeError(f"Tavily HTTP {exc.code}") from None
    except (OSError, ValueError, KeyError, TypeError):
        raise RuntimeError("Tavily 연결 또는 응답 오류") from None


def collect(jobs, search, mode, prefix, role):
    if mode not in ("auto", "required", "off"):
        raise ValueError("검색 모드 오류")
    if mode == "off":
        return [], [role+" 별도 검색 꺼짐"]
    refs, notes, seen = [], [], set()
    for label, query in jobs:
        try:
            rows = trace.search(search, query)
        except (RuntimeError, OSError) as exc:
            reason = str(exc) if search is tavily and isinstance(exc, RuntimeError) else "검색 서비스 오류"
            notes.append(f"{label} 검색 실패 · {reason}")
            if reason == "TAVILY_API_KEY 미설정":
                break
            continue
        count = 0
        for row in rows[:3]:
            if not isinstance(row, dict):
                continue
            url, body = row.get("url"), row.get("content")
            if not isinstance(url, str) or not isinstance(body, str) or not body.strip():
                continue
            try:
                parts = urlsplit(url)
                if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or re.search(r"\s", url):
                    continue
            except ValueError:
                continue
            count += 1
            if url in seen:
                continue
            seen.add(url)
            refs.append(dict(id=f"{prefix}{len(refs)+1}", category=label, url=url,
                             title=str(row.get("title") or parts.hostname)[:110], excerpt=body.strip()[:600]))
            trace.source(refs[-1]["id"], row, refs[-1]["title"], refs[-1]["excerpt"])
        if not count:
            notes.append(f"{label} 검색에서 유효한 자료를 확보하지 못했습니다.")
    if mode == "required" and (notes or not refs):
        raise RuntimeError(" / ".join(notes) or role+" 검색 실패")
    return refs, notes
