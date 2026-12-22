extends Node

signal changed
signal problem(message: String)
signal transferred(source: String, target: String)
signal reset

const Demo = preload("res://Connection/Demo.gd")
const SETTINGS := "user://office.cfg"
var demo := Demo.new()
var base_url := "http://127.0.0.1:8000"
var mode := 2
var server_kind := ""
var desktop_live := false
var desktop_root := ""
var current_query := ""
var development := {}
var assessment: Variant = null
var available := []
var models := {}
var id := ""
var title := ""
var status := ""
var progress := 0
var tasks := {}
var results := {}
var usage := {}
var finance_flow := {}
var logs := []
var last_id := 0
var busy := false
var syncing := false
var restoring := false
var generation := 0
var updated := ""
var error := ""

func _ready() -> void:
	var settings := ConfigFile.new()
	if settings.load(SETTINGS) == OK:
		base_url = settings.get_value("connection","url",base_url)
		mode = settings.get_value("connection","mode",0)
	if "--office-local" in OS.get_cmdline_user_args():
		mode = 2
		base_url = "http://127.0.0.1:8000"
	var timer := Timer.new()
	add_child(timer)
	timer.timeout.connect(poll)
	timer.start(1.3)
	load_models.call_deferred()

func select_server(url: String) -> void:
	mode = 2
	base_url = url
	available.clear()
	models.clear()
	server_kind = ""
	clear()
	await load_models()

func configure(next_mode: int, url: String) -> void:
	desktop_root = ""
	desktop_live = false
	mode = next_mode
	base_url = url.strip_edges().trim_suffix("/")
	var settings := ConfigFile.new()
	settings.set_value("connection","url",base_url)
	settings.set_value("connection","mode",mode)
	settings.save(SETTINGS)
	available.clear()
	models.clear()
	server_kind = ""
	clear()
	load_models()

func clear() -> void:
	generation += 1
	id = ""
	title = ""
	status = ""
	progress = 0
	tasks.clear()
	development = {}
	assessment = null
	current_query = ""
	results.clear()
	usage = {}
	finance_flow = {}
	logs.clear()
	last_id = 0
	busy = false
	syncing = false
	restoring = false
	updated = ""
	error = ""
	reset.emit()
	changed.emit()

func request(route: String, body := {}, after := 0) -> Dictionary:
	if mode != 2:
		return demo.request(route,id,body,mode==1,after)
	var path := "/projects/"+id+"/"+route
	match route:
		"models": path = "/models"
		"list","new": path = "/projects"
		"events": path += "?after_id=%d&limit=100" % after
	var client := HTTPRequest.new()
	add_child(client)
	client.timeout = 600 if route.begins_with("development") or route == "finance/actuals" else 12
	var method := HTTPClient.METHOD_POST if body or route == "retry" else HTTPClient.METHOD_GET
	var code := client.request(base_url+path,["Content-Type: application/json"],method,JSON.stringify(body) if body else "")
	if code != OK:
		client.queue_free()
		return {"fault":"주소를 확인하세요. "+error_string(code)}
	var response: Array = await client.request_completed
	client.queue_free()
	if response[0] != HTTPRequest.RESULT_SUCCESS:
		return {"fault":"서버에 연결할 수 없습니다. "+base_url+" · 연결 설정을 확인하세요."}
	var data = JSON.parse_string(response[3].get_string_from_utf8())
	if not data is Dictionary:
		return {"fault":"서버가 JSON 객체를 반환하지 않았습니다."}
	if response[1] < 200 or response[1] >= 300:
		return {"fault":"HTTP %d · %s" % [response[1],str(data.get("detail","요청 실패"))]}
	return data

func failed(data: Dictionary, required: String) -> bool:
	if data.has("fault") or not data.has(required):
		error = data.get("fault", "응답에 "+required+" 필드가 없습니다.")
		problem.emit(error)
		return true
	return false

func load_models() -> void:
	var token := generation
	var data := await request("models")
	if token != generation:
		return
	if failed(data,"models"):
		changed.emit()
		return
	models.clear()
	available = data.models
	if mode == 2 and data.get("live_path") == "/live" and base_url == "http://127.0.0.1:8000":
		desktop_root = base_url
		desktop_live = true
	server_kind = "LIVE" if mode == 2 and available and available[0].get("availability","") == "available" else "DEMO"
	if available.is_empty():
		error = "사용 가능한 모델이 없습니다."
		problem.emit(error)
		changed.emit()
		return
	var default_id: String = "gpt-6-luna"
	if not available.any(func(item): return item.model_id == default_id):
		default_id = available[0].model_id
		problem.emit("Luna 사용 불가 · 모델 설정에서 "+default_id+" 선택을 확인하세요.")
	for role in Demo.KEYS.slice(0,4):
		var setting: Dictionary = available.filter(func(item): return item.model_id == default_id)[0]
		var options: Array = setting.get("reasoning_efforts",[])
		models[role] = {"model_id":default_id,"reasoning_effort":"low" if "low" in options else null}
	error = ""
	changed.emit()

func start(prompt: String) -> void:
	if busy or prompt.is_empty() or models.is_empty():
		return
	clear()
	title = prompt
	await submit("new",{"prompt":prompt,"models":models.duplicate(true)})

func confirm(candidate: String, idea: String, customer: String, budget: Variant, ai_code := false) -> void:
	if busy or syncing or status != "awaiting_confirmation":
		return
	title = idea
	await submit("confirm",{"ai_code":ai_code,"candidate_id":candidate,"selected_idea":idea,
		"target_customer":customer if customer else null,"budget_krw":budget,"models":models.duplicate(true)})

func approve_finance(choice: String, version: int) -> void:
	var token := generation
	while syncing and token == generation:
		await get_tree().process_frame
	if busy or token != generation or status != "awaiting_finance_approval":
		return
	await submit("finance/approve", {"choice":choice, "approval_version":version})

func submit_actual(payload: Dictionary) -> void:
	if busy or syncing or status != "completed":
		return
	await submit("finance/actuals", payload)

func submit(route: String, payload: Dictionary) -> void:
	var token := generation
	busy = true
	changed.emit()
	var data := await request(route,payload)
	if token != generation:
		return
	busy = false
	if failed(data,"project_id"):
		changed.emit()
		return
	id = data.project_id
	status = data.get("status","queued")
	if route.begins_with("finance/"):
		finance_flow = {}
		for key in ["strategy","finance","marketing","report"]:
			results.erase(key)
	updated = ""
	error = ""
	changed.emit()
	poll()

func restore(item: Dictionary) -> void:
	clear()
	id = item.project_id
	title = item.selected_idea if item.selected_idea else "아이디어 탐색"
	status = item.status
	restoring = true
	changed.emit()
	poll()

func poll() -> void:
	if syncing or busy or id.is_empty():
		return
	var building: bool = development.get("status","") in ["queued","running"]
	if ((status == "completed" and not building) or status == "awaiting_confirmation" or (mode != 2 and status in ["failed","awaiting_finance_approval"])) and not restoring and not error and updated:
		return
	syncing = true
	var token := generation
	await sync_state(token)
	if token == generation:
		syncing = false
		changed.emit()

func sync_state(token: int) -> void:
	var state := await request("status")
	if token != generation or failed(state,"tasks"):
		return
	if status == "awaiting_finance_approval" and state.status != status:
		finance_flow = {}
		for key in ["finance","strategy","marketing","report"]:
			results.erase(key)
	var prior_dev: String = development.get("status","")
	assessment = state.get("assessment")
	development = state.get("development",{})
	if prior_dev != "completed" and development.get("status") == "completed" and not restoring:
		transferred.emit("report","development")
	status = state.status
	if mode == 2:
		server_kind = state.get("project_mode",server_kind)
	current_query = str(state.get("searching","")) if state.get("searching") else ""
	progress = int(state.progress)
	for task in state.tasks:
		tasks[task.task_key] = task
	var more := true
	while more:
		var before := last_id
		var page := await request("events",{},last_id)
		if token != generation or failed(page,"events"):
			return
		for item in page.events:
			if int(item.event_id) <= last_id:
				continue
			last_id = int(item.event_id)
			logs.append(item)
			if item.event_type == "result_saved" and item.task_key:
				results.erase(item.task_key)
			if not restoring and item.event_type == "handoff" and item.source_task_key and item.task_key:
				transferred.emit(item.source_task_key,item.task_key)
		more = page.events.size() >= 100 and int(page.next_after_id) > before
		last_id = maxi(last_id,int(page.next_after_id))
	restoring = false
	for key in tasks:
		if tasks[key].status == "completed" and not results.has(key):
			var result := await request("results/"+key)
			if token != generation or failed(result,"data"):
				return
			results[key] = result
	if mode == 2 and results.has("finance") and finance_flow.is_empty():
		var review := await request("finance/review")
		if token != generation:
			return
		if review.has("flow"):
			finance_flow = review.flow
	var counts := await request("usage")
	if token != generation or failed(counts,"usage"):
		return
	usage = counts
	updated = Time.get_time_string_from_system()
	error = ""
