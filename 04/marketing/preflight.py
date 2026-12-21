"""공통 runner 입력 파일을 읽기 전용으로 검사합니다. API 및 DB 호출 없음."""
import argparse
import json
from pathlib import Path
from pydantic import ValidationError
from .inputs import Request, ReportRequest


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("중복 JSON 키가 있습니다. 값을 하나로 확정하세요.")
        obj[key] = value
    return obj


def _invalid_number(value):
    raise ValueError("JSON에 유효하지 않은 숫자가 있습니다.")


def load_request(path):
    # UTF-8 BOM과 Windows PowerShell 기본 UTF-16 JSON을 모두 읽습니다.
    data = json.loads(Path(path).read_bytes(), object_pairs_hook=_unique,
                      parse_constant=_invalid_number)
    if not isinstance(data, dict):
        raise ValueError("최상위에 프로젝트 한 건의 JSON 객체가 필요합니다.")
    return data


def inspect(ctx, stage="auto"):
    if not isinstance(ctx, dict):
        raise ValueError("입력 객체가 필요합니다.")
    previous = ctx.get("previous_results")
    if stage == "auto":
        stage = "report" if isinstance(previous, dict) and "marketing" in previous else "marketing"
    if stage == "report":
        if __package__ == "marketing":
            import report
        else:
            from .. import report
        report.run(ctx)
        req = ReportRequest.model_validate(ctx)
    elif stage == "marketing":
        req = Request.model_validate(ctx)
    else:
        raise ValueError("marketing 또는 report 단계를 선택하세요.")
    f = req.previous_results.finance.data
    notes = []
    if not any(c.name == "marketing" for c in f.fixed_costs):
        notes.append("marketing 항목 없음 · 0원 적용")
    if not req.previous_results.research.data.sources:
        notes.append("정식 출처 없음 · 검증 필요")
    return f"{stage} · 월 한도 {f.limit:,}원" + "".join(" · " + x for x in notes)


def explain(exc):
    if isinstance(exc, ValidationError):
        messages = {"missing": "필수 항목 누락", "extra_forbidden": "계약에 없는 항목",
                    "int_type": "정수 필요", "string_type": "문자열 필요",
                    "greater_than_equal": "음수 사용 불가", "list_type": "배열 필요",
                    "none_required": "null 필요", "literal_error": "허용된 값과 불일치"}
        rows = []
        for error in exc.errors(include_input=False, include_url=False):
            path = ".".join(map(str, error["loc"])) or "입력"
            rows.append(path + " · " + messages.get(error["type"], error["msg"]))
        return "\n".join(rows)
    if isinstance(exc, json.JSONDecodeError):
        return f"JSON 문법 오류 · {exc.lineno}행 {exc.colno}열"
    if isinstance(exc, UnicodeError):
        return "문자 인코딩을 확인하세요."
    return str(exc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--stage", choices=["auto", "marketing", "report"], default="auto")
    args = parser.parse_args()
    failed = False
    for path in args.files:
        try:
            print("[통과]", path, inspect(load_request(path), args.stage))
        except (ValueError, OSError, RecursionError) as exc:
            failed = True
            print("[확인 필요]", path, explain(exc))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
