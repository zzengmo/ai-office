"""Exercise the HTTP flow on an isolated database. Explicit --live uses paid services."""
import argparse
import os
from pathlib import Path
import tempfile

from fastapi.testclient import TestClient


def check(live=False):
    with tempfile.TemporaryDirectory(prefix="office-check-") as storage:
        os.environ.update(AI_OFFICE_DB_PATH=str(Path(storage) / "test.db"),
                          AI_OFFICE_DEMO_MODE="0" if live else "1")
        from backend.main import app
        with TestClient(app) as client:
            def post(path, **payload):
                response = client.post(path, json=payload)
                if not response.is_success:
                    raise RuntimeError((path, response.status_code, response.json().get("detail")))
                return response.json()

            def expect(status):
                state = client.get(base + "/status").json()
                print(state["status"], state["progress"], flush=True)
                if state["status"] != status:
                    for task in state["tasks"]:
                        if task["error"]:
                            print(task["task_key"], task["error"].split("input_value")[0][:240])
                    raise AssertionError(status)

            assert client.get("/health").json()["status"] == "ok"
            result = post("/projects", prompt="초기 자금 300만 원으로 대학생을 위한 AI 모의면접 서비스를 만들고 싶어요")
            base = "/projects/" + result["project_id"]
            expect("awaiting_confirmation")
            candidate = client.get(base + "/results/discover").json()["data"]["candidates"][0]
            post(base + "/confirm", candidate_id=candidate["candidate_id"], budget_krw=3000000)
            expect("awaiting_finance_approval")
            assert client.get(base + "/results/marketing").status_code == 409
            review = client.get(base + "/finance/review").json()["flow"]
            post(base + "/finance/approve", choice="final", approval_version=review["approval_version"])
            expect("completed")
            for key in ("discover", "research", "strategy", "finance", "marketing", "report"):
                assert client.get(base + "/results/" + key).json()["data"]
            assert client.get(base + "/results/report").json()["data"]["markdown"]
            assert client.get(base + "/prototype").is_success
            usage = client.get(base + "/usage").json()
            print(usage["total"], flush=True)
            if live:
                assert usage["total"]["call_count"] > 0
                assert all(row["model_id"] == "gpt-6-luna" for row in usage["usage"])
            else:
                assert usage["total"]["call_count"] == 0
                finance = client.get(base + "/results/finance").json()["data"]
                assert finance["profit_krw"] == 520000
                post(base + "/finance/actuals", month="2026-10", customers=40, sales=400000,
                     fixed=400000, variable=200000)
                expect("awaiting_finance_approval")
                flow = client.get(base + "/finance/review").json()["flow"]
                assert flow["review"]["actual"]["delta"]["profit"] == -720000
                post(base + "/finance/approve", choice="keep", approval_version=flow["approval_version"])
                expect("completed")
            print("PASS")


def suite():
    import sys
    import unittest

    member_tests = Path(__file__).parent / "backend/tests/member03"
    sys.path.insert(0, str(member_tests.resolve()))
    with tempfile.TemporaryDirectory(prefix="office-suite-") as storage:
        os.environ.update(AI_OFFICE_DB_PATH=str(Path(storage) / "suite.db"), AI_OFFICE_DEMO_MODE="1")
        checks = unittest.TestSuite()
        for path in (member_tests.parent, member_tests):
            checks.addTests(unittest.TestLoader().discover(str(path)))
        checks.addTests(unittest.defaultTestLoader.loadTestsFromName("backend.marketing.test_member4"))
        return unittest.TextTestRunner().run(checks).wasSuccessful()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--live", action="store_true")
    group.add_argument("--suite", action="store_true")
    args = parser.parse_args()
    if args.suite:
        raise SystemExit(not suite())
    check(args.live)
