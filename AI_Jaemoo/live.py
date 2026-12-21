"""팀 규격의 실제 시장조사 입력으로 두 단계를 호출합니다."""
import argparse
import json
import os
from pathlib import Path
from backend import strategy, finance
from backend.config import load_api_keys

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="실제 API를 사용하는 전략 및 재무 분석")
    parser.add_argument("context", type=Path)
    parser.add_argument("--finance-model")
    parser.add_argument("--finance-effort")
    parser.add_argument("--search-mode", choices=["auto", "required", "off"], default="auto")
    args = parser.parse_args()
    ctx = json.loads(args.context.read_text(encoding="utf-8-sig"))
    load_api_keys()
    if not os.getenv("OPENAI_API_KEY") or not ctx.get("model_id") or ctx["model_id"] == "offline-example":
        parser.error("OPENAI_API_KEY 환경 변수와 실제 전략 model_id를 확인하세요.")
    from backend.strategy.report import render
    from uuid import UUID
    details = {}
    project = str(UUID(ctx["project_id"]))
    s = strategy.run(ctx, search_mode=args.search_mode, details=details)
    Path(f"strategy_{project}.md").write_text(render(s, details), encoding="utf-8")
    Path(f"strategy_{project}.json").write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
    context = {**ctx, "previous_results": {**ctx["previous_results"], "strategy": s}}
    if args.finance_model:
        context.update(model_id=args.finance_model, reasoning_effort=args.finance_effort)
    elif args.finance_effort:
        context["reasoning_effort"] = args.finance_effort
    f = finance.run(context, search_mode=args.search_mode)
    print(json.dumps({"strategy":s,"finance":f}, ensure_ascii=False, indent=2))
