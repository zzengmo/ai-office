extends RefCounted

const UI = preload("res://Panels/Kit.gd")
const Chart = preload("res://Charts/Amounts.gd")
const FIELDS := {
	"business_name":"사업명","problem":"문제","solution":"해결 방안","target_segments":"주요 고객",
	"market_findings":"시장 근거","claim":"조사 내용","competitors":"경쟁 분석","name":"항목",
	"strength":"강점","gap":"차별화 여지","limitations":"한계","source_ids":"근거 번호",
	"value_proposition":"핵심 가치","customer_segments":"고객군","revenue_model":"수익 구조",
	"swot":"SWOT","strengths":"강점","weaknesses":"약점","opportunities":"기회","threats":"위협",
	"mvp_features":"핵심 기능","pricing_assumptions":"가격 가정","price_krw":"판매가",
	"monthly_customers":"월 고객 수","basis":"산정 근거","risks":"위험 및 대응","risk":"위험","mitigation":"대응",
	"fixed_costs":"월 고정비","amount_krw":"금액","variable_cost_per_customer_krw":"고객당 변동비",
	"break_even_customers":"손익분기 고객 수","assumptions":"가정","persona":"대상 고객","brand_message":"브랜드 메시지",
	"channels":"채널별 계획","plan":"실행안","budget_krw":"예산","monthly_budget_krw":"월 총예산",
	"campaigns":"캠페인","title":"제목","content":"내용","ad_copy":"광고 문구","kpis":"성과 목표",
	"target":"목표","measurement":"측정 방법"
}

static func details(parent: Node, data: Dictionary, level := 0) -> void:
	for key in data:
		if not FIELDS.has(key):
			continue
		var value = data[key]
		var title: String = FIELDS[key]
		if value is Dictionary:
			UI.label(parent,title,17,UI.MINT)
			details(parent,value,level+1)
		elif value is Array and value and value.front() is Dictionary:
			UI.label(parent,title,17,UI.MINT)
			for item in value:
				var card := UI.col(UI.panel(parent,UI.CARD,12),6)
				details(card,item,level+1)
		else:
			var text := str(value)
			if value is Array:
				text = " · ".join(value) if value else "자료 없음"
			elif value == null:
				text = "산정 불가"
			elif key.ends_with("_krw"):
				text = UI.money(value)
			elif key in ["monthly_customers","break_even_customers"]:
				text = str(int(value))+"명"
			UI.paragraph(parent,title+"   "+text,UI.MUTED if level else UI.INK,15)

static func sources(parent: Node, entries: Array, ids := []) -> void:
	for entry in entries:
		if ids and entry.source_id not in ids:
			continue
		var box := UI.col(UI.panel(parent,UI.CARD,12),6)
		UI.paragraph(box,entry.source_id+"  "+entry.title,UI.MINT)
		UI.paragraph(box,entry.evidence,UI.INK,15)
		UI.paragraph(box,entry.retrieved_at,UI.MUTED,13)
		var url: String = entry.url
		if url.begins_with("https://") or url.begins_with("http://"):
			UI.paragraph(box,url,UI.MUTED,14)
			UI.button(box,"출처 열기 ↗",OS.shell_open.bind(url))

static func counts(parent: Node, row: Dictionary) -> void:
	if row.is_empty():
		UI.label(parent,"사용량 미집계",15,UI.MUTED)
		return
	var tokens := "입력 %d  ·  출력 %d 토큰" % [row.input_tokens,row.output_tokens]
	if row.untracked_calls > 0:
		tokens += "  ·  %d회 미집계" % row.untracked_calls
	var cost := "미집계" if row.estimated_cost_usd == null else "$%.6f" % row.estimated_cost_usd
	if row.cost_incomplete:
		cost += " (일부 미집계)"
	UI.paragraph(parent,"%d회 호출  ·  추정 %s\n%s" % [row.call_count,cost,tokens],UI.MUTED,15)

static func show_result(parent: Node, key: String, result: Dictionary, research: Dictionary) -> void:
	var data: Dictionary = result.data
	UI.paragraph(parent,result.summary,UI.INK,18)
	if key in ["finance","marketing"]:
		var items := []
		var card := UI.col(UI.panel(parent,"20203a",16),10)
		if key == "finance":
			UI.label(card,"월 손익 추정  ·  원",17,"ffcc72")
			items = [["매출",data.get("revenue_krw"),UI.MINT],["비용",data.get("cost_krw"),"ffb775"],
				["영업손익",data.get("profit_krw"),"9cbbff"]]
		else:
			UI.label(card,"채널별 예산 계획  ·  원",17,"ff98b2")
			for channel in data.get("channels",[]):
				items.append([channel.name,channel.budget_krw,"f69dbc"])
		var chart := Chart.new()
		card.add_child(chart)
		chart.render(items,key=="marketing")
	if key == "report":
		for section in data.sections:
			var block := UI.col(UI.panel(parent,"24243f",17),9)
			UI.paragraph(block,section.heading,UI.MINT,18)
			UI.paragraph(block,section.body,UI.INK,17)
	else:
		details(parent,data)
	sources(parent,data.get("sources",research.get("sources",[])),data.get("source_ids",[]))
