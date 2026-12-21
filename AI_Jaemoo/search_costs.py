"""실제 재무 검색만 확인하는 도구. OpenAI 호출 없음."""
import json
from pathlib import Path
from backend.finance.cost_search import lookup

idea = input("다시 검색할 사업 주제를 입력하세요 > ").strip()
if not idea:
    raise SystemExit("주제를 입력해야 합니다.")
refs, notes = lookup({"selected_idea":idea})
for note in notes:
    print(note)
for row in refs:
    print(row["id"], row["title"], row["url"], row["excerpt"], sep="\n")
Path(__file__).with_name("search_preview.json").write_text(
    json.dumps({"idea":idea,"references":refs,"limitations":notes},ensure_ascii=False,indent=2),encoding="utf-8")
print("검색 미리보기를 search_preview.json에 저장했습니다. 실제 분석은 live.py를 사용하세요.")
