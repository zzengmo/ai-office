"""Offline integration checks through the same FastAPI routes Godot uses."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.shared.demo import build_demo_handlers


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test.sqlite"

    def get(self, client, url):
        response = client.get(url)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def post(self, client, url, payload, status=200):
        response = client.post(url, json=payload)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def confirm(self, client):
        created = self.post(client, "/projects", {"prompt": "대학생 AI 모의면접"}, 202)
        url = "/projects/" + created["project_id"]
        state = self.get(client, url + "/status")
        self.assertEqual(state["progress"], 0)
        self.assertEqual(state["status"], "awaiting_confirmation")
        discovery = self.get(client, url + "/results/discover")
        candidate = discovery["data"]["candidates"][0]
        self.post(client, url + "/confirm", {
            "candidate_id": candidate["candidate_id"], "budget_krw": 1000000,
        }, 202)
        return url

    def test_full_pipeline_and_actuals(self):
        app = create_app(handlers=build_demo_handlers(), db_path=self.path)
        with TestClient(app) as client:
            url = self.confirm(client)
            state = self.get(client, url + "/status")
            self.assertEqual(state["status"], "awaiting_finance_approval")
            self.assertEqual(state["progress"], 60)
            self.assertNotIn("flow", self.get(client, url + "/results/finance")["data"])
            flow = self.get(client, url + "/finance/review")["flow"]
            self.assertEqual(len(flow["options"]), 3)
            self.post(client, url + "/finance/approve", {
                "choice": "final", "approval_version": flow["approval_version"],
            })
            self.assertEqual(self.get(client, url + "/status")["progress"], 100)
            self.assertEqual(self.get(client, url + "/status")["status"], "completed")
            strategy = self.get(client, url + "/results/strategy")["data"]
            self.assertIsInstance(strategy["pricing_assumptions"], dict)
            report = self.get(client, url + "/results/report")["data"]
            self.assertEqual(len(report["sections"]), 7)
            usage = self.get(client, url + "/usage")
            events = self.get(client, url + "/events")
            self.assertEqual(usage["total"]["call_count"], 0)
            self.assertEqual(self.get(client, url + "/events"), events)
            actual = {"month": "2026-12", "customers": 40, "sales": 400000,
                      "fixed": 400000, "variable": 200000}
            self.post(client, url + "/finance/actuals", actual)
            flow = self.get(client, url + "/finance/review")["flow"]
            self.assertEqual(flow["review"]["actual"]["delta"]["profit"], -720000)
            self.post(client, url + "/finance/approve", {
                "choice": "final", "approval_version": flow["approval_version"],
            })
            self.assertEqual(self.get(client, url + "/status")["status"], "completed")
            self.assertEqual(len(self.get(client, url + "/results/report")["data"]["sections"]), 8)
            self.post(client, url + "/finance/actuals", actual, 409)
        with TestClient(create_app(db_path=self.path)) as client:
            self.assertEqual(self.get(client, url + "/status")["status"], "completed")
            self.assertEqual(self.get(client, url + "/usage")["total"]["call_count"], 0)

    def test_failure_stops_downstream(self):
        handlers = build_demo_handlers()

        def failed_research(_):
            raise RuntimeError("offline research failure")

        handlers["research"] = failed_research
        with TestClient(create_app(handlers=handlers, db_path=self.path)) as client:
            url = self.confirm(client)
            state = self.get(client, url + "/status")
            self.assertEqual(state["status"], "failed")
            task_status = {task["task_key"]: task["status"] for task in state["tasks"]}
            self.assertEqual(task_status["research"], "failed")
            for role in ("strategy", "finance", "marketing", "report"):
                self.assertEqual(task_status[role], "skipped")
            self.assertEqual(client.get(url + "/results/report").status_code, 409)
