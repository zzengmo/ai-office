def render(result, detail, demo=False):
    def refs(row):
        return " ".join("[" + r + "]" for r in row["refs"])
    def table(*values):
        return "| " + " | ".join(str(v).replace("|","／").replace("\n"," ") for v in values) + " |"
    rows = ["# 사업전략 검토", ""]
    if demo:
        rows += ["> 모의 분석입니다. 경쟁사와 검색 자료, 가격, 점수는 모두 가상 예시입니다.", ""]
    rows += [result["summary"], "", "## 사업 타당성", "",
             "각 항목은 1~5점이며 동일한 비중입니다. 한 항목이라도 근거가 부족하면 종합 점수를 보류합니다. 점수는 성공 확률을 뜻하지 않습니다.", "",
             "| 평가 항목 | 점수 | 판단 근거 및 확인 과제 | 자료 |", "|---|---|---|---|"]
    for x in detail["ratings"]:
        rows.append(table(x["axis"], str(x["score"])+"/5" if x["score"] else "보류", x["reason"], refs(x)))
    rows += ["","## 경쟁사 비교","",result["data"]["pricing_assumptions"]["basis"],""]
    for x in detail["competitors"]:
        rows += [f"### {x['name']} {refs(x)}","",f"- 고객과 가격 · {x['target']} / {x['price']}",
                 f"- 강점 · {x['strength']}",f"- 미충족 수요 · {x['gap']}",f"- 우리 대응 · {x['response']}",""]
    if not detail["competitors"]:
        rows += ["비교할 자료가 부족합니다.",""]
    rows += ["## 위험과 대응","","| 위험 | 가능성 | 영향 | 조기 신호 | 대응 | 자료 |","|---|---|---|---|---|---|"]
    for x in detail["risks"]:
        rows.append(table(*(x[k] for k in ("risk","likelihood","impact","signal","mitigation")), ", ".join(x.get("source_ids", []))))
    rows += ["","## 첫 90일 실행 계획","","| 기간 | 목표 | 실행 | 확인 기준 |","|---|---|---|---|"]
    for x in detail["roadmap"]:
        rows.append(table(f"{x['day']-29}~{x['day']}일",x["goal"],x["action"],x["criterion"]))
    rows += ["","## 검색과 근거",""]
    rows.extend("- 검색어 · "+q for q in detail["search_queries"])
    rows.extend(f"- [{k}] {v['title']} · {v['url']}" for k,v in detail["sources"].items())
    rows += ["","## 한계",""] + ["- "+s for s in detail["limitations"]]
    return "\n".join(rows)+"\n"
