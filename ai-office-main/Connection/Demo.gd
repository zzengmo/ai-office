extends RefCounted

const KEYS := ["research","strategy","finance","marketing","report"]
const JOBS := ["기획·시장조사","전략 분석","재무 분석","마케팅","보고서 통합"]
const MODELS := [
	{"label":"Luna","model_id":"gpt-6-luna","reasoning_efforts":["low","medium"]},
	{"label":"Sol","model_id":"gpt-6.2-sol","reasoning_efforts":["low","medium"]},
	{"label":"Astra","model_id":"gpt-6.3-astra","reasoning_efforts":["low","medium"]},
	{"label":"Mini","model_id":"gpt-5.4-mini-2026-03-17","reasoning_efforts":[]}
]
const STORAGE := "user://demo_offices.json"
var projects := {}

func _init() -> void:
	if FileAccess.file_exists(STORAGE):
		var file := FileAccess.open(STORAGE, FileAccess.READ)
		if file:
			var saved = JSON.parse_string(file.get_as_text())
			if saved is Dictionary:
				projects = saved

func save() -> void:
	var file := FileAccess.open(STORAGE, FileAccess.WRITE)
	if file:
		file.store_string(JSON.stringify(projects))

func now() -> String:
	return Time.get_datetime_string_from_system(true) + "Z"

func discover(input: String) -> Dictionary:
	var choices := []
	var vague := input.length() <= 3
	for word in ["추천", "요즘", "뭐", "아이디어", "트렌드", "할 만", "할만", "뜨는"]:
		if input.contains(word):
			vague = true
	var ideas := [
		["가게 예약 도우미", "1인 매장 운영자", "영업 중 놓치는 예약 문의", "반복되는 문의부터 자동화할 수 있어요."],
		["면접 연습 코치", "취업 준비생", "반복 면접 연습의 비용 부담", "학교 커뮤니티에서 초기 수요를 확인하기 쉬워요."],
		["영수증 정리 비서", "프리랜서", "매달 반복되는 지출 정리", "한 달치 영수증으로 시간 절감 효과를 비교할 수 있어요."]
	]
	if not vague:
		ideas = [[input, "초기 이용 고객", "기존 업무의 시간 부담", "입력한 주제를 바탕으로 시범 운영 범위를 확인합니다."]]
	for idea in ideas:
		choices.append({"candidate_id":str(choices.size()+1), "title":idea[0], "target_customer":idea[1],
			"problem":idea[2], "reason":idea[3], "source_ids":["D1"]})
	return {"candidates":choices,"sources":[source("D1")],"limitations":["시연용 가상 사례입니다. 실제 시장 조사와 무관합니다."]}

func source(id: String) -> Dictionary:
	return {"source_id":id,"title":"시연용 고객 인터뷰 (가상)","url":"",
		"evidence":"매주 반복되는 업무에 드는 시간을 줄이고 싶다는 가상 응답","retrieved_at":now()}

func create(body: Dictionary, fail: bool) -> Dictionary:
	var id := Crypto.new().generate_random_bytes(12).hex_encode()
	var p := {"project_id":id, "selected_idea":null,"created_at":now(),"status":"awaiting_confirmation",
		"tasks":[], "events":[], "results":{}, "models":body.models, "fail":fail,"progress":0}
	projects[id] = p
	task(p, "discover", "completed", "아이디어 확인 대기")
	result(p, "discover", "아이디어 후보", discover(body.prompt))
	save()
	return {"project_id":id,"status":p.status}

func task(p: Dictionary, key: String, state: String, message: String) -> void:
	var role := "research" if key == "discover" else key
	var model = p.models.get(role,{}).get("model_id", null)
	p.tasks.append({"task_key":key,"status":state,"message":message,"model_id":model,"error":null})

func event(p: Dictionary, kind: String, key: String, message: String, previous = null, ref = null) -> void:
	p.events.append({"event_id":p.events.size()+1,"event_type":kind,"message":message,
		"task_key":key,"source_task_key":previous,"created_at":now(),"result_id":ref})

func result(p: Dictionary, key: String, summary: String, data: Dictionary) -> void:
	p.results[key] = {"project_id":p.project_id,"task_key":key,"summary":summary,"data":data}
	event(p,"result_saved",key, "후보 준비 완료" if key=="discover" else JOBS[KEYS.find(key)]+" 결과 저장",null,p.results.size())

func confirm(p: Dictionary, body: Dictionary) -> Dictionary:
	if p.status != "awaiting_confirmation":
		return {"fault":"이미 실행한 프로젝트입니다."}
	p.status = "running"
	p.selected_idea = body.selected_idea
	p.customer = body.target_customer
	p.budget = body.budget_krw
	p.models = body.models
	p.started = Time.get_unix_time_from_system()
	for key in KEYS:
		task(p,key,"queued","순서 대기")
	advance(p)
	save()
	return {"project_id":p.project_id,"status":p.status}

func advance(p: Dictionary) -> void:
	if p.status != "running":
		return
	var elapsed := Time.get_unix_time_from_system() - float(p.started)
	for i in 5:
		var current: Dictionary = p.tasks[i+1]
		var key: String = KEYS[i]
		if current.status == "completed":
			continue
		if current.status == "queued":
			current.status = "running"
			current.message = JOBS[i]+" 진행 중"
			event(p,"task_started",key,current.message)
			if i > 0:
				event(p,"handoff",key,JOBS[i-1]+" → "+JOBS[i]+" 자료 전달",KEYS[i-1],i+1)
			save()
		if elapsed < 4 + i * 6:
			return
		if p.fail and i == 0:
			current.status = "failed"
			current.error = "시연용 조사 서버 연결 실패"
			current.message = current.error
			event(p,"task_failed",key,current.error)
			for k in range(2,6):
				p.tasks[k].status = "skipped"
				p.tasks[k].message = "선행 업무 실패로 중단"
			p.status = "failed"
			save()
			return
		current.status = "completed"
		current.message = JOBS[i]+" 완료"
		make_result(p, i)
		p.progress = (i+1)*20
	p.status = "completed"
	event(p,"project_completed","report","최종 사업계획서 완성",null,6)
	save()

func make_result(p: Dictionary, i: int) -> void:
	var title: String = p.selected_idea
	var customer: String = p.customer if p.customer else "초기 고객"
	var limits := ["모든 수치와 인터뷰는 시연용 가정입니다."]
	var marketing := 200000 if p.budget == null else mini(200000, int(p.budget * 0.2))
	var fixed := 600000 + marketing
	match i:
		0:
			result(p, "research", title+"의 첫 고객은 "+customer+"입니다.", {
				"business_name":title,"problem":"반복 업무에 드는 시간이 큽니다.","solution":"자주 쓰는 기능부터 자동화합니다.",
				"target_segments":[customer],"market_findings":[{"claim":"시간 절약이 주요 선택 기준입니다.","source_ids":["S1"]}],
				"competitors":[{"name":"기존 수작업","strength":"추가 비용 없음","gap":"반복 입력 필요"}],
				"sources":[source("S1")],"limitations":limits})
		1:
			result(p,"strategy","2주 무료 체험 후 월 19,000원 구독으로 전환합니다.",{
				"value_proposition":"반복 작업을 한 번의 요청으로 줄입니다.","customer_segments":[customer],
				"revenue_model":"월 구독","swot":{"strengths":["간편한 시작"],"weaknesses":["초기 데이터 부족"],
				"opportunities":["업무 자동화 수요"],"threats":["무료 대체재"]},"mvp_features":["입력","자동 처리","결과 공유"],
				"pricing_assumptions":{"price_krw":19000,"monthly_customers":80,"basis":"시범 가격 가정"},
				"risks":[{"risk":"낮은 전환율","mitigation":"고객 인터뷰 주 1회"}],"source_ids":["S1"],"limitations":limits})
		2:
			result(p,"finance","월 유료 고객 80명 기준 추정 영업손익은 %d원입니다." % (1280000-fixed),{
				"period":"monthly","currency":"KRW","price_krw":19000,"monthly_customers":80,
				"fixed_costs":[{"name":"운영비","amount_krw":600000},{"name":"marketing","amount_krw":marketing}],
				"variable_cost_per_customer_krw":3000,"revenue_krw":1520000,"cost_krw":fixed+240000,
				"profit_krw":1280000-fixed,"break_even_customers":ceili(fixed/16000.0),"assumptions":["월 80명 구독"],"limitations":limits})
		3:
			var ads := int(marketing * 0.6)
			result(p,"marketing","커뮤니티 체험단과 검색 광고로 첫 고객을 모집합니다.",{
				"persona":customer,"brand_message":"반복 업무에 쓰던 시간을 되찾으세요.",
				"channels":[{"name":"검색 광고","plan":"의도 중심 키워드","budget_krw":ads},
				{"name":"커뮤니티","plan":"체험단 모집","budget_krw":marketing-ads}],"monthly_budget_krw":marketing,
				"campaigns":[{"title":"2주 체험","content":"첫 사용 후기 모집"}],"ad_copy":"지금 "+title+"을 경험하세요.",
				"kpis":[{"name":"가입","target":"100명","measurement":"월간 신규 가입"}],"source_ids":["S1"],"limitations":limits})
		4:
			var sections := [{"heading":"사업 개요","body":title+" · "+customer}]
			for k in 4:
				sections.append({"heading":JOBS[k],"body":p.results[KEYS[k]].summary})
			sections.append({"heading":"위험 및 한계","body":limits[0]})
			sections.append({"heading":"출처","body":p.results.research.data.sources[0].title})
			var md := ""
			for part in sections:
				md += "## "+part.heading+"\n"+part.body+"\n\n"
			result(p,"report","부서별 결과를 통합했습니다.",{"title":title+" 사업계획서","sections":sections,
				"markdown":md,"source_ids":["S1"],"limitations":limits})

func request(route: String, id: String, body: Dictionary, fail: bool, after: int) -> Dictionary:
	match route:
		"models": return {"models":MODELS}
		"new": return create(body, fail)
		"list":
			var items := []
			for project in projects.values():
				advance(project)
				items.push_front({"project_id":project.project_id,"selected_idea":project.selected_idea,
					"status":project.status,"created_at":project.created_at})
			return {"projects":items}
	var p: Dictionary = projects[id]
	advance(p)
	match route:
		"confirm": return confirm(p,body)
		"status": return {"project_id":id,"status":p.status,"progress":p.progress,"tasks":p.tasks.duplicate(true)}
		"events": return {"events":p.events.slice(after),"next_after_id":p.events.size()}
		"usage":
			var rows := []
			for role in KEYS.slice(0,4):
				rows.append({"role":role,"model_id":p.models.get(role,{}).get("model_id"),"call_count":0,
					"input_tokens":0,"output_tokens":0,"untracked_calls":0,"estimated_cost_usd":0,"cost_incomplete":false})
			return {"project_id":id,"usage":rows,"total":{"call_count":0,"input_tokens":0,"output_tokens":0,"untracked_calls":0,"estimated_cost_usd":0,"cost_incomplete":false}}
	return p.results.get(route.get_file(),{"fault":"결과를 기다리는 중입니다."})
