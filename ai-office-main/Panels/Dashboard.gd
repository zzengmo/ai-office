extends RefCounted

const UI = preload("res://Panels/Kit.gd")
const Results = preload("res://Panels/Results.gd")
const Chart = preload("res://Charts/Amounts.gd")

func tab(tabs: TabContainer, title: String) -> VBoxContainer:
	var scroller := ScrollContainer.new()
	scroller.name = title
	scroller.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	tabs.add_child(scroller)
	return UI.col(UI.panel(scroller,"1d2039",18),14)

func build(tabs: TabContainer, api) -> void:
	var research: Dictionary = api.results.research.data
	var market := tab(tabs,"시장")
	UI.paragraph(market,research.get("business_name",api.title),UI.MINT,21)
	for finding in research.get("market_findings",[]):
		UI.paragraph(market,finding.claim,UI.INK)
		UI.label(market,"근거  " + " · ".join(finding.source_ids),14,UI.MUTED,true)
	for rival in research.get("competitors",[]):
		var card := UI.col(UI.panel(market),8)
		UI.paragraph(card,rival.name,UI.MINT,18)
		UI.paragraph(card,"강점   "+rival.strength)
		UI.paragraph(card,"기회   "+rival.gap,"ffcc72")
	if api.results.has("strategy"):
		var plan: Dictionary = api.results.strategy.data
		var strategy := tab(tabs,"전략")
		if api.assessment != null:
			Results.metric(strategy,"사업성 평가","%d / 100" % int(api.assessment),UI.MINT)
		UI.paragraph(strategy,plan.get("value_proposition",""))
		var labels := {"strengths":"강점","weaknesses":"약점","opportunities":"기회","threats":"위협"}
		for key in labels:
			Results.fact(strategy,labels[key]," · ".join(plan.get("swot",{}).get(key,[])),210)
		for risk in plan.get("risks",[]):
			var card := UI.col(UI.panel(strategy),8)
			UI.paragraph(card,risk.risk,UI.BAD)
			UI.paragraph(card,risk.mitigation)
			if risk.get("source_ids",[]):
				UI.label(card,"근거  "+" · ".join(risk.source_ids),14,UI.MUTED,true)
	if api.results.has("finance"):
		var data: Dictionary = api.results.finance.data
		var finance := tab(tabs,"손익")
		var chart := Chart.new()
		finance.add_child(chart)
		chart.render([["월 매출",data.revenue_krw,"91caff"],["월 비용",data.cost_krw,"ffcc72"],["월 손익",data.profit_krw,UI.MINT]])
		var threshold = data.get("break_even_customers")
		Results.metric(finance,"손익분기 고객 수",UI.quantity(threshold,"명") if threshold != null else "산정 불가",UI.MINT)
		if threshold != null and data.get("monthly_customers") != null:
			var gap := int(data.monthly_customers) - int(threshold)
			Results.metric(finance,"예상 고객 수 기준","%s명 %s" % [UI.group(str(absi(gap))),"부족" if gap<0 else "여유"],UI.BAD if gap<0 else UI.MINT)
		var history := []
		for entry in api.finance_flow.get("actuals",[]).slice(-6):
			var observed: Dictionary = entry.get("actual",entry)
			if observed.has("sales") and entry.has("month"):
				history.append([entry.month+" 실매출",observed.sales,"91caff"])
				Results.signed_money(finance,entry.month+" 실손익",observed.sales-observed.fixed-observed.variable)
		if history:
			var actual_chart := Chart.new()
			finance.add_child(actual_chart)
			actual_chart.render(history)
	if api.results.has("marketing"):
		var marketing := tab(tabs,"마케팅")
		var data: Dictionary = api.results.marketing.data
		UI.paragraph(marketing,data.get("brand_message",""),UI.MINT,18)
		var rows := []
		for channel in data.channels:
			rows.append([channel.name,channel.budget_krw])
		if rows and data.monthly_budget_krw:
			var chart := Chart.new()
			marketing.add_child(chart)
			chart.render(rows,true)
		else:
			UI.label(marketing,"유료 채널 배정액 0원",16,UI.MUTED)
		for goal in data.get("kpis",[]):
			Results.fact(marketing,goal.name,goal.target+" · "+goal.measurement,150)
	var sources := tab(tabs,"근거")
	for source in research.get("sources",[]):
		var card := UI.col(UI.panel(sources),8)
		UI.paragraph(card,source.source_id+"  "+source.title,UI.MINT)
		UI.paragraph(card,source.evidence)
		if source.url.begins_with("https://") or source.url.begins_with("http://"):
			UI.button(card,"원문 열기 ↗",OS.shell_open.bind(source.url))
	if not research.get("sources",[]):
		UI.paragraph(sources,"등록된 시장조사 자료가 없습니다.",UI.MUTED)
	var usage := tab(tabs,"사용량")
	var total: Dictionary = api.usage.get("total",{})
	Results.metric(usage,"모델 호출",UI.quantity(total.get("call_count",0),"회"))
	Results.metric(usage,"입력 토큰",UI.quantity(total.get("input_tokens"),""))
	Results.metric(usage,"출력 토큰",UI.quantity(total.get("output_tokens"),""))
	var amount = total.get("estimated_cost_usd")
	Results.metric(usage,"추정 비용","요율 또는 기록 확인 필요" if amount == null or total.get("cost_incomplete") else "$%.4f" % amount)
	for item in api.usage.get("usage",[]):
		Results.metric(usage,str(item.role)+"  ·  "+str(item.get("model_id","")),UI.quantity(item.call_count,"회"))
