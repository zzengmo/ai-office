"""Run the current approval and evidence chain without network requests."""
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from backend.app import create_app
from backend.shared.demo import build_demo_handlers
from backend import trace


def check():
    handlers = build_demo_handlers()
    research = handlers["research"]

    def with_source(item):
        result = research(item)
        result.output.data["sources"] = [dict(source_id="S1", url="https://example.org/coffee",
                                             title="원두", evidence="원가 예시", retrieved_at="2026-12-21")]
        return result

    handlers["research"] = with_source
    original = handlers["strategy"]

    def traced_strategy(item):
        result = original(item)
        trace.source("T3", {"url": "https://example.org/risk"}, "위험 사례", "원가 상승")
        result.output.data["risks"] = [dict(risk="원가 상승", mitigation="견적 확인",
                                         source_ids=["S1", "T3"])]
        result.output.data["limitations"].append("전략 검색 참고 [T3] https://example.org/risk")
        return result

    handlers["strategy"] = traced_strategy
    with tempfile.TemporaryDirectory() as folder:
        with TestClient(create_app(db_path=Path(folder)/"test.db", handlers=handlers)) as client:
            project = client.post("/projects", json={"prompt":"커피 원두 판매"}).json()
            base = "/projects/" + project["project_id"]
            client.post(base + "/confirm", json=dict(candidate_id="candidate-01", budget_krw=1000000)).raise_for_status()
            assert client.get(base+"/status").json()["status"] == "awaiting_finance_approval"
            client.post(base+"/finance/approve",json=dict(choice="final",approval_version=1)).raise_for_status()
            evidence = client.get(base+"/evidence").json()
            assert evidence["state"]["status"] == "completed", evidence["state"]
            for key in ("finance", "marketing", "report"):
                strategy = evidence["notes"][key]["inputs"]["strategy"]["data"]
                assert strategy["risks"][0]["source_ids"] == ["S1", "T3"]
            text = evidence["results"]["report"]["data"]["markdown"]
            assert "T3" in text and "https://example.org/risk" in text and "원가 상승" in text
            print("PASS: strategy sources -> approved finance -> marketing -> report")


if __name__ == "__main__":
    check()
