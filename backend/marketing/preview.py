import argparse
import json
from pathlib import Path
from langchain_core.callbacks import UsageMetadataCallbackHandler
from . import run, finalize, Request, Proposal
from .demo import sample, draft
from .preflight import load_request, inspect, explain
if __package__ == "marketing":
    import report
    from report.output.preview import render
else:
    from .. import report
    from ..report.output.preview import render


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--input",type=Path)
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    try:
        ctx = load_request(args.input) if args.input else sample()
        if args.input:
            inspect(ctx, "marketing" if args.live else "report")
    except (OSError, ValueError) as exc:
        parser.error(explain(exc))
    usage=UsageMetadataCallbackHandler()
    if args.live:
        marketing=run(ctx,config={"callbacks":[usage]})
    elif args.input:
        marketing=ctx["previous_results"]["marketing"]
    else:
        marketing=finalize(Request.model_validate(ctx),Proposal.model_validate(draft()))
    # 공통 서버 없이 테스트할 때만 인계 과정을 재현합니다.
    completed=dict(ctx, model_id=None,reasoning_effort=None,
        previous_results=dict(ctx["previous_results"],marketing=marketing))
    result=report.run(completed)
    mode="luna" if args.live else ("saved" if args.input else "demo")
    folder=Path("outputs")/mode
    if args.input:
        # 외부 파일은 원본 폴더와 분리하고 같은 사업을 다시 검사해도 이전 실행을 보존합니다.
        from uuid import UUID, uuid4
        folder = Path("outputs") / "projects" / str(UUID(ctx["project_id"])) / (mode+"-"+uuid4().hex)
    folder.mkdir(exist_ok=True,parents=True)
    label=("가상 사업 자료" if not args.input else "제공된 자료")+" · "+mode
    finance = completed["previous_results"]["finance"]["data"]
    limit = sum(c["amount_krw"] for c in finance["fixed_costs"] if c["name"] == "marketing")
    html=render(result,marketing,label,limit)
    for key,value in dict(input=ctx,completed=completed,marketing=marketing,report=result,usage=usage.usage_metadata).items():
        (folder/(key+".json")).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf8")
    (folder/"report.md").write_text(result["data"]["markdown"],encoding="utf8")
    (folder/"index.html").write_text(html,encoding="utf8")
    print(folder.resolve(),list(usage.usage_metadata))


if __name__=="__main__":
    main()
