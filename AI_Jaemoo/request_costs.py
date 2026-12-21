import sys
from pathlib import Path
from backend.finance.cost_search import request_text

idea = " ".join(sys.argv[1:]).strip() or input("확정한 사업 주제를 입력하세요 > ").strip()
text = request_text({"selected_idea":idea})
Path(__file__).with_name("research_request.txt").write_text(text, encoding="utf-8-sig")
print(text)
print("2번 전달용 research_request.txt 저장 완료")
