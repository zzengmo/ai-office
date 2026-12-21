extends RefCounted
const UI = preload("res://Panels/Kit.gd")

static func brief(text: Variant, limit := 48) -> String:
	var s := str(text).replace("\n"," ").strip_edges()
	if s.length() <= limit:
		return s
	var end := s.left(limit).rfind(" ")
	return s.left(end if end > limit * 0.65 else limit)+"…"

static func metric(parent: Node, name: String, value: String, color := UI.INK) -> void:
	var line := UI.row(parent,6)
	UI.label(line,name,15,UI.MUTED,true)
	UI.label(line,value,17,color)

static func signed_money(parent: Node, name: String, value: Variant) -> void:
	metric(parent,name,UI.money(value),UI.BAD if value != null and value < 0 else UI.MINT)

static func fact(parent: Node, title: String, text: Variant, limit := 48) -> void:
	if text == null or str(text).is_empty():
		return
	UI.label(parent,title,14,UI.MUTED)
	UI.paragraph(parent,brief(text,limit),UI.INK,16)

static func show_result(parent: Node, key: String, result: Dictionary, research: Dictionary) -> void:
	var d: Dictionary = result.data
	var box := UI.col(UI.panel(parent,UI.CARD,16),11)
	match key:
		"marketing":
			fact(box,"핵심 고객",d.get("persona",""),38)
			metric(box,"월 배정액",UI.money(d.monthly_budget_krw),UI.MINT)
			for ch in d.channels.slice(0,4):
				metric(box,brief(ch.name,17),UI.money(ch.budget_krw))
			if d.get("campaigns",[]):
				fact(box,"첫 캠페인",d.campaigns[0].title,32)
			if d.get("kpis",[]):
				fact(box,"성과 목표 · 가설",str(d.kpis[0].name)+"  "+str(d.kpis[0].target),34)
			UI.label(box,"초안만 작성 · 게시 및 결제 없음",14,"ffcc72")
		"research":
			fact(box,"사업 방향",d.business_name, 30)
			fact(box,"예상 고객"," · ".join(d.target_segments), 30)
			var names := []
			for item in d.competitors.slice(0,3):
				names.append(item.name)
			fact(box,"주요 경쟁사"," · ".join(names),40)
			if d.market_findings:
				fact(box,"시장 기회 · 조사 해석",d.market_findings[0].claim,54)
			var refs := []
			for finding in d.market_findings:
				for code in finding.source_ids:
					if code not in refs:
						refs.append(code)
			metric(box,"인용 근거"," · ".join(refs.slice(0,5)) if refs else "추가 검증 필요",UI.MINT)
		"discover":
			for item in d.candidates:
				fact(box,"검토 후보",item.title,36)
		"strategy":
			fact(box,"핵심 차별점",d.value_proposition)
			fact(box,"사업 모델",d.revenue_model,42)
			var price = d.pricing_assumptions
			if price is Array and price:
				price = price[0]
			if price is Dictionary:
				metric(box,"단가 가정",UI.money(price.price_krw),UI.MINT)
			if d.risks:
				fact(box,"주의할 점",d.risks[0].risk,38)
			if d.mvp_features:
				fact(box,"먼저 검증할 기능",d.mvp_features[0],32)
		"finance":
			metric(box,"월 예상 매출",UI.money(d.revenue_krw))
			metric(box,"월 예상 비용",UI.money(d.cost_krw))
			signed_money(box,"월 영업손익",d.profit_krw)
			metric(box,"손익분기",UI.quantity(d.break_even_customers,"명") if d.break_even_customers!=null else "도달 불가")
			if d.assumptions:
				fact(box,"적용 가정",d.assumptions[0],42)
		"report":
			fact(box,"사업 방향",research.get("solution",d.title))
			metric(box,"보고서",str(d.sections.size())+"개 기본 섹션",UI.MINT)
	if key in ["strategy","marketing"]:
		var ids: Array = d.get("source_ids",[])
		UI.label(box,"참고  "+"  ".join(ids.slice(0,5)) if ids else "AI 가설 · 근거 추가 확인 필요",14,UI.MUTED)

