"""Uvicorn entry point: uvicorn backend.main:app --reload."""

from __future__ import annotations

import os
from pathlib import Path

from backend.app import create_app
from backend.research.agent import ResearchAgent
from backend.shared.demo import build_demo_handlers
from backend.shared.integrations.member03 import run_finance, run_strategy
from backend.shared.integrations.member04 import run_marketing, run_report
from backend.shared.workflow.runner import StageHandler


def _build_handlers() -> dict[str, StageHandler]:
    try:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    except ImportError:
        pass
    demo_mode = os.getenv("AI_OFFICE_DEMO_MODE", "1").strip().lower() not in {
        "0",
        "false",
        "no",
    }
    if demo_mode:
        return build_demo_handlers()

    return live_handlers()


def live_handlers():
    research_agent = ResearchAgent.from_env()
    handlers = {"marketing": run_marketing, "report": run_report}
    handlers["discover"] = research_agent.discover
    handlers["research"] = research_agent.research
    handlers["strategy"] = run_strategy
    handlers["finance"] = run_finance
    return handlers


handlers = _build_handlers()
app = create_app(handlers=handlers, live_mode=os.getenv("AI_OFFICE_DEMO_MODE", "1").strip().lower() in {"0", "false", "no"})

