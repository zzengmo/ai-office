extends Control

const UI = preload("res://Panels/Kit.gd")
const Results = preload("res://Panels/Results.gd")
const STATES := {"idle":"대기", "queued":"대기", "running":"업무 중", "completed":"완료",
	"unsupported":"지원 범위 확인", "unverified":"검수 필요",
	"skipped":"중단", "failed":"실패", "discovering":"탐색 중", "awaiting_confirmation":"선택 대기","awaiting_finance_approval":"재무 승인 대기","":"준비"}
const MODES := ["시연 데이터","시연 데이터 · 조사 실패","서버 연결"]

@onready var world = $Studio
@onready var api = $Projects
var title: Label
var mode_button: Button
var selected_mode := false
var stage: Label
var prompt: LineEdit
var start_button: Button
var entry: PanelContainer
var run_bar: PanelContainer
var run_text: Label
var run_action: Button
var steps := []
var sound_button: Button
var chimes := preload("res://Audio/Chimes.gd").new()
var latest: Label
var report: Button
var dashboard: Button
var web: Button
var today_button: Button
var toolbar: VBoxContainer
var zoom_label: Label
var follow_button: Button
var last_speech := ""
var previous_focus: WeakRef
var tags := []
var bubble: PanelContainer
var dialogue: Label
var overlay: ColorRect
var sheet: PanelContainer
var content: VBoxContainer
var scroll: ScrollContainer
var page := ""
var selected := -1
var staff_life := false
var pressed_at := Vector2.ZERO
var dragging := false
var moved := false
var notice: PanelContainer
var message: Label
var notice_timer := 0.0
var idea: LineEdit
var use_ai_code := false
var customer: LineEdit
var budget: LineEdit
var model_rows := {}
var active_candidate := 0
var last_detail := ""
var last_agenda_state := ""
var shown_choices := false
var restoring_layout := false

func _ready() -> void:
	var font := SystemFont.new()
	font.font_names = ["Pretendard","Malgun Gothic","Apple SD Gothic Neo","Noto Sans CJK KR","Noto Sans KR","sans-serif"]
	font.font_weight = 500
	theme = Theme.new()
	theme.default_font = font
	theme.default_font_size = 16
	add_child(chimes)
	world.cue.connect(chimes.play)
	build_map_ui()
	build_bars()
	build_dialog()
	for child in get_children():
		if child is Control:
			child.z_index = 10
	api.changed.connect(refresh)
	api.problem.connect(toast)
	api.transferred.connect(world.enqueue)
	api.reset.connect(reset_map)
	api.reopened.connect(open_today)
	resized.connect(layout)
	layout()
	refresh()

func _draw() -> void:
	var sky := preload("res://Assets/skyline.png")
	var factor := maxf(size.x/sky.get_width(),size.y/sky.get_height())
	draw_texture_rect(sky,Rect2(Vector2((size.x-sky.get_width()*factor)/2,0),sky.get_size()*factor),false)

func build_map_ui() -> void:
	for i in world.ROLES.size():
		var tag := UI.button(self,"",open_staff.bind(i),false,10)
		tag.custom_minimum_size.y = 30
		tag.add_theme_font_size_override("font_size",15)
		tag.add_theme_color_override("font_color",Color(world.COLORS[i]))
		tags.append(tag)
	bubble = UI.panel(self,"fff4d9",10,10)
	bubble.mouse_filter = MOUSE_FILTER_IGNORE
	dialogue = UI.label(bubble,"",16,"262039")
	bubble.hide()
	toolbar = UI.col(self,5)
	var plus := UI.button(toolbar,"",zoom_by.bind(1.2))
	UI.icon(plus,"plus")
	plus.tooltip_text = "확대"
	zoom_label = UI.label(toolbar,"100%",14,UI.INK)
	zoom_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	var minus := UI.button(toolbar,"",zoom_by.bind(1/1.2))
	UI.icon(minus,"minus")
	minus.tooltip_text = "축소"
	var center := UI.button(toolbar,"",home)
	UI.icon(center,"home")
	center.tooltip_text = "사무실 전체 보기"
	follow_button = UI.button(toolbar,"추적",toggle_follow,false,6)
	follow_button.toggle_mode = true
	follow_button.tooltip_text = "업무 중인 직원 따라가기"

func build_bars() -> void:
	var header := UI.panel(self,"16172eef",0,0)
	header.set_anchors_and_offsets_preset(PRESET_TOP_WIDE)
	header.offset_bottom = 70
	var row := UI.row(header,12)
	UI.label(row,"  ")
	var logo := TextureRect.new()
	logo.texture = preload("res://Assets/logo.png")
	logo.stretch_mode = TextureRect.STRETCH_KEEP_CENTERED
	row.add_child(logo)
	var brand := UI.label(row,"AI OFFICE",24)
	brand.add_theme_constant_override("outline_size",1)
	brand.add_theme_color_override("font_outline_color",Color(UI.INK))
	UI.label(row,"  /  ",19,"6c6892")
	title = UI.label(row,"새 프로젝트",17,UI.INK,true)
	stage = UI.label(row,"",15,UI.MINT)
	mode_button = UI.button(row,"",choose_connection)
	mode_button.add_theme_color_override("font_color",Color(UI.MINT))
	UI.button(row,"부서 현황",open_operations)
	UI.icon(UI.button(row,"프로젝트",open_history),"folder")
	UI.icon(UI.button(row,"모델 설정",open_models),"sliders")
	sound_button = UI.button(row,"",toggle_sound)
	update_sound_icon()
	UI.label(row,"  ")
	for button in row.get_children():
		if button is Button:
			button.size_flags_vertical = SIZE_SHRINK_CENTER

	entry = UI.panel(self,"24223ffc",9,16)
	var ask := UI.row(entry,12)
	var sparkle := TextureRect.new()
	sparkle.texture = preload("res://Assets/ui_spark.png")
	sparkle.stretch_mode = TextureRect.STRETCH_KEEP_CENTERED
	sparkle.custom_minimum_size.x = 38
	ask.add_child(sparkle)
	prompt = UI.field(ask,"어떤 사업을 시작하고 싶나요?  예) 100만 원으로 가능한 창업")
	prompt.add_theme_stylebox_override("normal",UI.style("24223f",8,"",6))
	prompt.add_theme_font_size_override("font_size",18)
	prompt.text_submitted.connect(func(_text): begin())
	start_button = UI.button(ask,"아이디어 탐색",begin,true,21)
	UI.icon(start_button,"arrow")
	start_button.icon_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	run_bar = UI.panel(self,"1e1d38fa",10)
	var line := UI.row(run_bar,10)
	var column := UI.col(line,7)
	var track := UI.row(column,6)
	steps.resize(world.ROLES.size())
	for i in [0,1,2,3,5,4]:
		var part := UI.button(track,"",open_staff.bind(i),false,8)
		part.custom_minimum_size.y = 36
		part.add_theme_font_size_override("font_size",14)
		part.size_flags_horizontal = SIZE_EXPAND_FILL
		part.tooltip_text = world.NAMES[i]+" · "+world.JOBS[i]+" 결과 보기"
		steps[i] = part
	run_text = UI.label(column,"",14,UI.MUTED,true)
	run_action = UI.button(line,"",run_clicked,true)
	var footer := UI.panel(self,"16172ed9",8,0)
	footer.set_anchors_and_offsets_preset(PRESET_BOTTOM_WIDE)
	footer.offset_top = -58
	var bottom := UI.row(footer,14)
	UI.icon(UI.button(bottom,"업무 기록",open_logs),"logs")
	var desk := UI.button(bottom,"진행 · 근거",open_desk.bind("home"))
	desk.tooltip_text = "현재 업무와 자료, 전달 내역 확인"
	today_button = UI.button(bottom,"오늘 할 일",open_today)
	latest = UI.label(bottom,"",15,UI.MUTED,true)
	dashboard = UI.button(bottom,"분석 보드",open_dashboard)
	web = UI.button(bottom,"웹 데모",open_staff.bind(5),true)
	report = UI.button(bottom,"사업계획서",open_report)
	UI.icon(report,"doc")

func toggle_sound() -> void:
	chimes.toggle()
	update_sound_icon()

func update_sound_icon() -> void:
	UI.icon(sound_button,"silent" if chimes.muted else "sound")
	sound_button.tooltip_text = "효과음 켜기" if chimes.muted else "효과음 끄기"

func update_step(index: int, state: String) -> void:
	var part: Button = steps[index]
	var color: String = world.COLORS[index]
	var bg := "30304f"
	var prefix := ""
	match state:
		"completed":
			prefix = "✓  "
			bg = color+"26"
		"running":
			prefix = "●  "
			bg = color+"45"
		"failed", "unsupported", "unverified":
			prefix = "!  "
			bg = "652d49"
			color = UI.BAD
		_:
			color = UI.MUTED
	var box := UI.style(bg,7)
	if state=="running":
		box.border_width_bottom = 3
		box.border_color = Color(color)
	part.add_theme_stylebox_override("normal",box)
	part.add_theme_color_override("font_color",Color(color))
	part.text = prefix + world.JOBS[index]
	part.tooltip_text = world.NAMES[index]+" · "+STATES.get(state,"대기")

func build_dialog() -> void:
	overlay = ColorRect.new()
	overlay.color = Color("060e1e94")
	add_child(overlay)
	overlay.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	overlay.gui_input.connect(func(event):
		if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
			close_sheet())
	overlay.hide()
	sheet = UI.panel(self,"1c1c35",22,18)
	sheet.hide()
	notice = UI.panel(self,"432639",12)
	message = UI.paragraph(notice,"",UI.BAD)
	notice.hide()

func layout() -> void:
	queue_redraw()
	var width := size.x - (484 if page in ["staff","logs"] else 0)
	for bar in [entry,run_bar]:
		bar.size = Vector2(minf(968,width-52),72)
		bar.position = Vector2((width-bar.size.x)/2,size.y-148)
	toolbar.position = Vector2(width-86,size.y-410)
	world.layout(Rect2(0,78,width,size.y-236))
	position_sheet()
	notice.size.x = minf(780,size.x-60)
	notice.position = Vector2((size.x-notice.size.x)/2,86)

func position_sheet() -> void:
	if page.is_empty():
		return
	var side := page in ["staff","logs"]
	var width := 460 if side else (920 if page=="choices" else 720)
	var height := 520 if page=="connection" else 710
	sheet.size = Vector2(minf(width,size.x-44),size.y-160 if side else minf(height,size.y-120))
	sheet.position = Vector2(size.x-sheet.size.x-20,86) if side else (size-sheet.size)/2

func open_sheet(key: String, heading: String) -> void:
	var owner_control := get_viewport().gui_get_focus_owner()
	if page.is_empty():
		previous_focus = weakref(owner_control) if owner_control is LineEdit else null
	if owner_control is LineEdit:
		UI.commit(owner_control)
		owner_control.release_focus()
	dragging = false
	page = key
	chimes.play("open")
	if page != "staff":
		world.select(-1)
	UI.empty(sheet)
	overlay.visible = key not in ["staff","logs"]
	var stack := UI.col(sheet,16)
	var heading_row := UI.row(stack)
	if key=="staff":
		UI.portrait(heading_row,selected,56,world.COLORS[selected])
	UI.label(heading_row,heading,23,UI.INK,true)
	UI.button(heading_row,"닫기  ×",close_sheet)
	scroll = ScrollContainer.new()
	scroll.size_flags_vertical = SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	stack.add_child(scroll)
	content = UI.col(scroll,14)
	sheet.show()
	sheet.modulate.a = 0.55
	create_tween().tween_property(sheet,"modulate:a",1.0,0.12)
	layout()

func close_sheet() -> void:
	page = ""
	world.select(-1)
	sheet.hide()
	overlay.hide()
	layout()
	if previous_focus:
		var field = previous_focus.get_ref()
		if field and field.is_visible_in_tree() and field.editable:
			field.grab_focus()
		previous_focus = null

func toast(text: String) -> void:
	message.text = text.left(230)
	notice_timer = 5
	notice.show()
	notice.size.y = 0

func reset_map() -> void:
	last_speech = ""
	close_sheet()
	world.clear()
	shown_choices = false
	active_candidate = 0
	restoring_layout = false
	notice.hide()

func begin() -> void:
	if api.busy or not entry.visible or overlay.visible:
		return
	var text := UI.commit(prompt)
	if text.is_empty():
		prompt.grab_focus()
		toast("궁금한 창업 주제나 질문을 입력하세요.")
	elif not api.models:
		api.load_models()
		toast("모델 목록을 다시 확인하고 있어요.")
		open_connection()
	elif api.desktop_live and not selected_mode:
		mode_picker(text)
	else:
		api.start(text)

func mode_picker(text: String) -> void:
	open_sheet("connection","AI 실행 방식 선택")
	UI.paragraph(content,Results.brief(text,100) if text else "새 프로젝트에 사용할 실행 방식을 선택하세요.",UI.MINT,19)
	UI.button(content,"LIVE  ·  실제 AI로 조사하고 분석",select_mode.bind(true,text),true)
	UI.paragraph(content,"입력 내용이 OpenAI와 Tavily로 전송됩니다. API 사용료가 발생하며 분석에 수 분이 걸릴 수 있어요.",UI.MUTED,15)
	UI.button(content,"DEMO  ·  무료 예시로 체험",select_mode.bind(false,text))
	UI.paragraph(content,"입력한 주제에 예시 수치와 준비된 웹 체험을 적용합니다. AI 호출은 0회입니다.",UI.MUTED,15)
	UI.button(content,"서버 주소 설정",open_connection)

func select_mode(live: bool, text: String) -> void:
	if api.busy or not api.desktop_root:
		return
	var target: String = api.desktop_root + ("/live" if live else "")
	close_sheet()
	if api.base_url != target or api.models.is_empty():
		await api.select_server(target,text.is_empty())
	if api.base_url != target or api.error or api.models.is_empty():
		return
	selected_mode = true
	refresh()
	if text and api.id.is_empty() and prompt.text.strip_edges() == text:
		api.start(text)

func choose_connection() -> void:
	if api.desktop_live and api.id.is_empty():
		mode_picker("")
	else:
		open_connection()

func open_desk(section: String) -> void:
	if api.id.is_empty():
		toast("먼저 아이디어를 입력하세요.")
		return
	if api.mode != 2:
		toast("연결 설정에서 백엔드 서버를 선택하세요.")
		return
	if not (api.base_url.begins_with("http://") or api.base_url.begins_with("https://")):
		toast("서버 주소를 확인하세요.")
		return
	if OS.shell_open(api.base_url+"/projects/"+api.id.uri_encode()+"/desk#"+section) != OK:
		toast("브라우저를 열 수 없습니다.")

func run_clicked() -> void:
	if api.error:
		if api.id.is_empty():
			api.load_models()
		else:
			api.poll()
	elif api.status == "awaiting_confirmation":
		open_choices()
	elif api.status == "awaiting_finance_approval":
		open_finance_review()
	elif api.status == "failed" and api.mode == 2:
		open_retry()
	elif api.status in ["completed","failed"]:
		selected_mode = false
		api.clear()
		prompt.grab_focus()
	else:
		for index in world.ROLES.size():
			if task_for(index).get("status")=="running":
				open_staff(index)
				return
		open_logs()

func task_for(i: int) -> Dictionary:
	if i == 5:
		return api.development
	if i == 0 and not api.tasks.has("research"):
		return api.tasks.get("discover",{})
	return api.tasks.get(world.ROLES[i],{})

func refresh() -> void:
	if api.restoring:
		restoring_layout = true
	world.sync_session(api.status,restoring_layout)
	title.text = api.title if api.title else "새 프로젝트"
	mode_button.text = "●  "+(api.server_kind if api.mode == 2 and api.server_kind else MODES[api.mode])
	if api.mode == 2 and api.server_kind == "DEMO":
		mode_button.text = "●  DEMO · 무료 예시"
	if api.desktop_live and api.id.is_empty() and not selected_mode:
		mode_button.text = "실행 방식 선택"
		start_button.text = "시작 방식 선택"
	elif api.server_kind == "LIVE":
		start_button.text = "AI 분석 시작"
	else:
		start_button.text = "예시 체험"
	stage.text = STATES.get(api.status,"") if api.id else ""
	entry.visible = api.id.is_empty()
	start_button.disabled = api.busy or (api.models.is_empty() and not api.error)
	run_bar.visible = not entry.visible
	dashboard.visible = api.results.has("research")
	report.disabled = not api.results.has("report")
	web.visible = api.mode == 2 and (api.status == "completed" or api.development.get("commerce",false))
	web.text = "쇼핑몰 운영" if api.development.get("commerce",false) else ("제작 범위" if api.development.get("status") == "unsupported" else "결과물")
	today_button.visible = api.mode == 2 and not api.id.is_empty()
	var items: Array = api.agenda.get("tasks",[])
	today_button.text = "오늘 할 일 · %d" % items.size() if items.size() else "오늘 할 일"
	latest.text = "직원을 클릭해 말을 걸거나 담당 업무를 확인해 보세요."
	if api.logs:
		latest.text = api.logs.back().message
	if api.current_query:
		latest.text = "Tavily 검색 중 · "+api.current_query
	elif api.agenda.get("checked_at"):
		var counts: Dictionary = api.agenda.get("counts",{})
		latest.text = "운영 점검 · 주문 %d건 · 재고 경고 %d개 옵션" % [
			int(counts.get("awaiting_confirmation",0))+int(counts.get("awaiting_shipment",0)),
			int(counts.get("low_stock",0))+int(counts.get("sold_out",0))]
	if api.results.has("report"):
		report.add_theme_color_override("font_color",Color(UI.MINT))
	else:
		report.remove_theme_color_override("font_color")
	var action := "업무 기록"
	var summary: String = STATES.get(api.status,"")
	for i in world.ROLES.size():
		var task := task_for(i)
		var state: String = task.get("status","idle")
		world.people[i].set_work(state,restoring_layout)
		update_step(i,state)
		if state == "running":
			action = "담당 직원"
		if state == "running" or state == "failed":
			summary = task.get("label",task.get("message","진행 중")) if state=="running" else world.JOBS[i]+" · 문제 확인 필요"
	if api.status=="discovering":
		steps[0].text = "●  아이디어 탐색"
	if not api.restoring:
		restoring_layout = false
	if api.status == "awaiting_confirmation":
		action = "아이디어 확인"
		summary = "아이디어를 선택하고 분석을 시작하세요."
	elif api.status == "awaiting_finance_approval":
		action = "재무안 검토·승인"
		summary = "재무 대안 비교 후 확정해 주세요."
	elif api.status in ["completed","failed"]:
		action = "새 프로젝트"
	if api.status == "failed" and api.mode == 2:
		action = "원인 확인 · 재시도"
	if page == "retry" and api.status != "failed":
		close_sheet()
	if page == "finance_review" and api.status != "awaiting_finance_approval":
		close_sheet()
	if api.status == "completed":
		summary = "결과물을 실행하고 검수·공개 화면을 확인하세요." if api.development.get("status") == "completed" else "사업계획서를 확인하세요."
		if api.agenda.get("storefront",false):
			summary = "오늘 할 일에서 주문과 재고를 확인하세요."
		if api.development.get("status") == "unsupported":
			stage.text = "보고서만 완료"
			summary = "보고서 완성 · 결과물 제작 범위를 확인하세요."
	if api.error:
		latest.text = api.error
		action = "다시 연결"
	run_action.text = action
	run_action.disabled = api.busy
	run_text.text = "%s   %d%%   ·   %s" % [api.server_kind+"  ·  "+summary,api.progress,api.updated]
	if api.status == "awaiting_confirmation" and not shown_choices and api.results.has("discover") and not page and not api.syncing:
		open_choices()
	if page == "today" and last_agenda_state != str(api.agenda):
		UI.empty(content)
		fill_today()
	if page in ["staff","logs"] and not (page=="staff" and staff_life):
		var signature := str([api.development,api.tasks,api.logs.size(),api.usage,api.results.keys()])
		if last_detail != signature:
			last_detail = signature
			var offset := scroll.scroll_vertical
			UI.empty(content)
			if page == "staff":
				fill_staff()
			else:
				fill_logs()
			scroll.set_deferred("scroll_vertical",offset)

func _process(delta: float) -> void:
	track_work(delta)
	notice_timer -= delta
	if notice_timer <= 0:
		notice.hide()
	var reserved: Array[Rect2] = []
	for person in world.people:
		var feet: Vector2 = world.to_global(person.position)
		reserved.append(Rect2(feet-Vector2(15,45)*world.scale,Vector2(30,43)*world.scale))
	for i in world.ROLES.size():
		var person = world.people[i]
		var tag: Button = tags[i]
		var status: String = STATES.get(person.status,"대기")
		var live := false
		if person.motion in ["walk","send","receive","carry"]:
			status = "인계"
			live = true
		elif world.routines.active.has(i):
			status = world.routines.label(i)
		elif person.status == "running":
			live = true
		var caption := "%s  ·  %s" % [world.NAMES[i],world.JOBS[i]]
		if world.is_gathered():
			caption = world.NAMES[i]
		elif world.routines.active.has(i):
			caption = "%s  ·  %s" % [world.NAMES[i],status]
		elif status != "대기":
			caption += "   "+status
		if tag.text != caption:
			tag.text = caption
			var color: String = UI.BAD if person.status=="failed" else world.COLORS[i]
			if person.status=="failed":
				live = true
			var box := UI.style(color if live else "1c1934f7",7,color)
			box.content_margin_left = 10
			box.content_margin_right = 10
			box.border_width_bottom = 3
			tag.add_theme_stylebox_override("normal",box)
			tag.add_theme_color_override("font_color",Color("1c1934" if live else color))
			tag.reset_size()
		var feet: Vector2 = world.to_global(person.position)
		var face := Rect2(feet-Vector2(15,46)*world.scale,Vector2(30,46)*world.scale)
		var offset := 0.0
		if person.motion and absf(person.position.x)<65:
			offset = signf(person.position.x)*maxf(0,tag.size.x/2-absf(person.position.x)*world.scale.x+5)
		var target := Vector2(feet.x+offset,face.position.y-3)
		if i==4 and not world.is_gathered() and (world.phase or world.routines.using_center()):
			target.y = feet.y+tag.size.y+3
		if world.is_gathered() and i in [2,3]:
			target = feet + Vector2(-56 if i==2 else 56,-10)
		place_label(tag,target,reserved)
		tag.visible = tag.visible and feet.y>70 and face.position.y<size.y-145
	bubble.visible = world.speaker >= 0
	if bubble.visible:
		var anchor: Button = tags[world.speaker]
		if dialogue.text != world.speech:
			dialogue.text = world.speech
			bubble.reset_size()
		var above := Vector2(anchor.position.x+anchor.size.x/2,anchor.position.y-6)
		place_label(bubble,above,reserved)
		bubble.visible = bubble.visible and anchor.visible

func place_label(control: Control, target: Vector2, obstacles: Array[Rect2]) -> void:
	var box := Rect2((target-Vector2(control.size.x/2,control.size.y)).round(),control.size)
	if box.end.x < 0 or box.position.x > world.area.end.x:
		control.hide()
		return
	box.position.x = clampf(box.position.x,5,world.area.end.x-box.size.x-5)
	for attempt in obstacles.size()+1:
		var bottom := box.end.y
		for occupied in obstacles:
			if occupied.intersects(box):
				bottom = minf(bottom,occupied.position.y-4)
		if bottom == box.end.y:
			break
		box.position.y = bottom-box.size.y
	control.position = box.position.round()
	control.visible = box.position.y>71 and box.end.y<size.y-141
	if control.visible:
		obstacles.append(box)

func toggle_follow() -> void:
	if not follow_button.button_pressed:
		home()

func track_work(delta: float) -> void:
	if dragging or page:
		return
	if world.is_gathered() and follow_button.button_pressed:
		world.zoom = lerpf(world.zoom,1.0,1.0-exp(-delta*4.0))
		world.pan = world.pan.lerp(Vector2.ZERO,1.0-exp(-delta*4.0))
		world.layout(world.area)
		zoom_label.text = "%d%%" % roundi(world.zoom*100)
		return
	var index := -1
	for i in world.people.size():
		if world.people[i].status == "running":
			index = i
			break
	if index >= 0 and not world.phase and world.speaker < 0:
		var line: String = ["아이디어와 시장 근거를 대조하고 있어요.","경쟁사와 위험 요인을 검토하고 있어요.","비용과 손익분기를 계산하고 있어요.","승인 예산에 맞춰 채널을 고르고 있어요.","부서별 결과를 취합하고 있어요.",api.development.get("label","웹 화면을 만들고 있어요.")][index]
		if api.current_query:
			line = "검색 중 · " + Results.brief(api.current_query,24)
		if line != last_speech:
			last_speech = line
			world.say(index,line,3.8)
	if not follow_button.button_pressed:
		return
	var factor := 1.0 - exp(-delta*4.0)
	world.zoom = lerpf(world.zoom,1.62 if index >= 0 else 1.0,factor)
	var dest := Vector2.ZERO
	if index >= 0:
		dest = (Vector2(0,165) - world.people[index].position) * world.scale
	world.pan = world.pan.lerp(dest,factor)
	world.layout(world.area)
	zoom_label.text = "%d%%" % roundi(world.zoom*100)

func zoom_by(factor: float) -> void:
	follow_button.button_pressed = false
	world.magnify(factor,world.area.get_center())
	zoom_label.text = "%d%%" % roundi(world.zoom*100)

func home() -> void:
	zoom_by(0.1)

func _input(event: InputEvent) -> void:
	var active := get_viewport().gui_get_focus_owner()
	if active is LineEdit and active.has_ime_text() and event is InputEventKey and event.pressed:
		if event.keycode in [KEY_ENTER,KEY_KP_ENTER,KEY_ESCAPE]:
			if event.keycode == KEY_ESCAPE:
				active.cancel_ime()
			else:
				active.apply_ime()
			get_viewport().set_input_as_handled()
			return
	if event.is_action_pressed("ui_cancel"):
		close_sheet()
		
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and not event.pressed:
		if dragging and not moved and event.position.distance_to(pressed_at) < 6:
			pick_at(event.position)
		dragging = false
	elif event is InputEventMouseMotion and dragging:
		if event.position.distance_to(pressed_at) > 5:
			moved = true
		if moved:
			follow_button.button_pressed = false
			world.pan += event.relative
			world.layout(world.area)

func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed and not overlay.visible:
		match event.button_index:
			MOUSE_BUTTON_LEFT:
				pressed_at = event.position
				dragging = true
				moved = false
				
			MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN:
				follow_button.button_pressed = false
				world.magnify(1.2 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 1/1.2,event.position)
				zoom_label.text = "%d%%" % roundi(world.zoom*100)

func pick_at(point: Vector2) -> void:
	var local: Vector2 = world.to_local(point)
	for person in world.people:
		if Rect2(person.position-Vector2(16,44),Vector2(32,46)).has_point(local):
			open_staff(person.role)
			return
	var x := roundi(local.y/16 + local.x/32)
	var y := roundi(local.y/16 - local.x/32)
	if x >= 0 and y >= 0 and x < 20 and y < 20:
		var department: int = world.zone(x,y)
		if department:
			open_staff(department-1)
			return
	close_sheet()

func open_connection() -> void:
	open_sheet("connection","연결 설정")
	UI.label(content,"실행 환경",17,UI.MINT)
	var modes := OptionButton.new()
	UI.decorate(modes)
	content.add_child(modes)
	for item in MODES:
		modes.add_item(item)
	modes.select(api.mode)
	UI.paragraph(content,"시연 데이터는 가상 사례로 동작합니다. 조사 실패 모드에서는 첫 분석 단계에서 멈춥니다.",UI.MUTED)
	UI.label(content,"FastAPI 서버 주소")
	var url := UI.field(content,"http://127.0.0.1:8000",api.base_url)
	UI.paragraph(content,"적용하면 시작 화면으로 이동합니다. 이전 작업은 프로젝트 목록에서 다시 열 수 있습니다.",UI.MUTED,15)
	UI.button(content,"적용",func():
		var address := url.text.strip_edges()
		if modes.selected == 2 and not (address.begins_with("http://") or address.begins_with("https://")):
			toast("http:// 또는 https://로 시작하는 서버 주소를 입력하세요.")
			return
		selected_mode = false
		api.configure(modes.selected,address),true)

func open_history() -> void:
	open_sheet("history","프로젝트 · "+api.server_kind)
	if api.desktop_live:
		UI.button(content,"실행 방식 전환 · 다른 프로젝트 목록",mode_picker.bind(""))
	var target := content
	if api.mode == 2:
		UI.button(content,"이전 프로젝트 손익 비교 ↗",func(): OS.shell_open(api.base_url+"/"))
	UI.button(content,"＋  새 프로젝트",func():
		prompt.text = ""
		selected_mode = false
		api.clear()
		prompt.grab_focus(),true)
	var data: Dictionary = await api.request("list")
	if not is_instance_valid(target) or target != content:
		return
	if api.failed(data,"projects"):
		UI.paragraph(content,api.error,UI.BAD)
		return
	if data.projects.is_empty():
		UI.label(content,"저장된 프로젝트가 없습니다.",16,UI.MUTED)
	for item in data.projects:
		var card := UI.col(UI.panel(content),8)
		UI.paragraph(card,item.selected_idea if item.selected_idea else "아이디어 탐색",UI.INK,18)
		var row := UI.row(card)
		var delivery_label: String = str(item.delivery_label) if item.get("delivery_label") else STATES.get(item.status,"")
		UI.label(row,item.created_at+"  ·  "+delivery_label,14,UI.MUTED,true)
		if item.get("prompt",""):
			UI.paragraph(card,"원래 질문 · "+Results.brief(item.prompt,120),UI.MUTED,14)
			UI.button(row,"원문으로 새로 시작",reuse_prompt.bind(item.prompt))
		UI.button(row,"열기",api.restore.bind(item))

func reuse_prompt(text: String) -> void:
	api.clear()
	selected_mode = false
	prompt.text = text
	prompt.grab_focus()
	prompt.caret_column = text.length()

func open_models() -> void:
	open_sheet("models","직원별 모델 설정")
	if api.available.is_empty():
		UI.button(content,"연결 설정",open_connection)
		return
	model_controls(content)
	UI.button(content,"저장",func():
		store_models()
		close_sheet(),true)

func model_controls(parent: Node) -> void:
	model_rows.clear()
	var locked: bool = api.status in ["queued","running","completed","failed"] or api.busy
	if locked:
		UI.paragraph(parent,"실행 중인 프로젝트에는 시작 시점의 설정이 적용됩니다. 아래 선택은 다음 프로젝트에 사용합니다.",UI.MUTED,15)
	for i in 4:
		var key: String = world.ROLES[i]
		var row := UI.row(parent)
		UI.portrait(row,i,38,world.COLORS[i])
		UI.label(row,world.JOBS[i],16,world.COLORS[i],true)
		var pick := OptionButton.new()
		var effort := OptionButton.new()
		for option in [pick,effort]:
			UI.decorate(option)
			option.custom_minimum_size.x = 180
			row.add_child(option)
		for item in api.available:
			pick.add_item(item.label)
			if item.model_id == api.models[key].model_id:
				pick.select(pick.item_count-1)
		model_rows[key] = [pick,effort]
		pick.item_selected.connect(load_efforts.bind(effort,null))
		load_efforts(pick.selected,effort,api.models[key].reasoning_effort)
	UI.label(parent,"개발 · 로컬 웹 제작     /     보고 · 저장된 결과 통합",14,UI.MUTED)

func load_efforts(index: int, pick: OptionButton, current: Variant) -> void:
	pick.clear()
	pick.add_item("기본 추론")
	for item in api.available[index].reasoning_efforts:
		pick.add_item(item)
		if current == item:
			pick.select(pick.item_count-1)
	pick.disabled = pick.item_count == 1

func store_models() -> void:
	for key in model_rows:
		var controls: Array = model_rows[key]
		var effort: OptionButton = controls[1]
		api.models[key] = {"model_id":api.available[controls[0].selected].model_id,
			"reasoning_effort":effort.text if effort.selected > 0 else null}

func open_choices() -> void:
	if not api.results.has("discover") or not api.available or api.syncing:
		toast("후보 또는 모델 목록을 기다리는 중입니다.")
		return
	shown_choices = true
	var data: Dictionary = api.results.discover.data
	open_sheet("choices","아이디어 확인")
	if api.mode == 2:
		UI.button(content,"후보별 장단점과 검색 근거 비교 ↗",open_desk.bind("discover"))
	UI.paragraph(content,"후보를 고르고 아래 주제·대상·예산을 수정하세요. 확정하면 시장조사를 시작합니다.",UI.MINT,15)
	if data.candidates.is_empty():
		UI.paragraph(content,"후보가 없습니다. 새 질문으로 시작하세요.")
		UI.button(content,"새 프로젝트",api.clear)
		return
	var cards := UI.row(content)
	for i in data.candidates.size():
		var item: Dictionary = data.candidates[i]
		var selected_card: bool = i == active_candidate
		var backdrop := UI.panel(cards,"263445" if selected_card else UI.CARD,14)
		if selected_card:
			backdrop.add_theme_stylebox_override("panel",UI.style("20394a",14,UI.MINT,14))
		var card := UI.col(backdrop,9)
		UI.paragraph(card,Results.brief(item.title,34),UI.MINT,17)
		UI.paragraph(card,Results.brief(item.target_customer,32),UI.INK,15)
		
		UI.paragraph(card,Results.brief(item.reason,44),UI.MUTED,14)
		UI.paragraph(card,"근거  "+" · ".join(item.source_ids.slice(0,4)) if item.source_ids else "검증 전 가설",UI.MUTED,14)
		if data.candidates.size() > 1:
			UI.button(card,"선택됨" if active_candidate==i else "선택",choose.bind(i),active_candidate==i)
	UI.label(content,"사업 주제",16)
	idea = UI.field(content,"주제를 입력하세요.")
	var row := UI.row(content)
	customer = UI.field(row,"대상 고객 (선택)")
	budget = UI.numeric(row,"초기 예산 (선택)","원")
	idea.max_length = 300
	customer.max_length = 300
	var chosen: Dictionary = data.candidates[active_candidate]
	idea.text = chosen.title
	customer.text = chosen.target_customer
	use_ai_code = false
	if api.mode == 2:
		var info := UI.paragraph(content,"제작 범위 확인 중…",UI.MINT,15)
		if api.server_kind == "LIVE":
			var toggle := CheckBox.new()
			toggle.text = "AI 직접 개발 · 기존 유형도 새 코드로 제작 (추가 비용)"
			content.add_child(toggle)
			toggle.toggled.connect(func(enabled: bool):
				use_ai_code = enabled
				preview_brief(idea.text,info))
		idea.text_changed.connect(func(text: String): preview_brief(text,info))
		preview_brief(idea.text,info)
	model_rows.clear()
	UI.label(content,"직원별 모델은 상단 모델 설정에서 변경할 수 있어요.",14,UI.MUTED)
	var action := UI.button(scroll.get_parent(),"결과물 확정 · 분석 시작  →",confirm,true)
	action.disabled = api.busy

func preview_brief(topic: String, info: Label) -> void:
	var token: int = api.generation
	await get_tree().create_timer(0.25).timeout
	if not is_instance_valid(info) or not info.is_inside_tree() or api.generation != token or idea.text != topic:
		return
	if topic.strip_edges().is_empty():
		info.text = "제작할 주제를 입력하세요."
		return
	var result: Dictionary = await api.request("brief",{"selected_idea": topic.strip_edges(),"ai_code":use_ai_code})
	if is_instance_valid(info) and info.is_inside_tree() and api.generation == token and idea.text == topic:
		info.text = result.get("summary","제작 범위를 확인하지 못했습니다.")
		info.add_theme_color_override("font_color",Color(UI.BAD if result.get("kind") == "unsupported" else UI.MINT))

func choose(index: int) -> void:
	store_models()
	var previous := budget.text
	active_candidate = index
	open_choices()
	budget.text = previous

func confirm() -> void:
	if api.busy or api.syncing:
		return
	UI.commit(idea)
	UI.commit(customer)
	var value := UI.number(budget)
	if not idea.text.strip_edges():
		toast("사업 주제를 입력하세요.")
		return
	if value == "invalid":
		toast("예산은 0 이상의 원 단위 정수로 입력하세요.")
		return
	store_models()
	var chosen: Dictionary = api.results.discover.data.candidates[active_candidate]
	var token: int = api.generation
	await api.confirm(chosen.candidate_id,idea.text.strip_edges(),customer.text.strip_edges(),null if not value else value.to_int(),use_ai_code)
	if api.generation == token and api.status != "awaiting_confirmation" and page == "choices":
		close_sheet()

func open_staff(index: int) -> void:
	selected = index
	staff_life = api.id.is_empty()
	world.select(index)
	open_sheet("staff",world.NAMES[index]+"   ·   "+world.JOBS[index])
	last_detail = ""
	fill_staff()

func switch_staff(life: bool) -> void:
	if staff_life == life:
		return
	staff_life = life
	UI.empty(content)
	fill_staff()
	scroll.scroll_vertical = 0

func fill_staff() -> void:
	var tabs := UI.row(content,8)
	for life in [true,false]:
		var tab := UI.button(tabs,"상태와 대화" if life else "담당 업무",switch_staff.bind(life),staff_life==life)
		tab.size_flags_horizontal = SIZE_EXPAND_FILL
	if staff_life:
		var life_panel := preload("res://Panels/StaffLife.gd").new()
		content.add_child(life_panel)
		life_panel.setup(world,selected)
		return
	if selected == 5:
		developer_panel(content)
		return
	var key: String = world.ROLES[selected]
	if selected==0 and not api.tasks.has("research"):
		key="discover"
	var task := task_for(selected)
	var state: String = task.get("status","idle")
	var line := UI.row(content)
	UI.label(line,STATES.get(state,"대기"),16,world.COLORS[selected],true)
	UI.label(line,api.server_kind,14,UI.MUTED)
	if api.results.has(key):
		Results.show_result(content,key,api.results[key],api.results.get("research",{}).get("data",{}))
		if key=="strategy" and api.assessment!=null:
			Results.metric(content,"사업성 · AI 평가",str(int(api.assessment))+" / 100",UI.MINT)
		if key=="finance" and api.status=="awaiting_finance_approval":
			UI.button(content,"재무안 비교 · 승인",open_finance_review,true)
		if key=="discover" and api.status=="awaiting_confirmation":
			UI.button(content,"사업 방향 선택",open_choices,true)
		if key == "marketing" and api.status == "completed" and api.mode == 2:
			UI.button(content,"쇼츠 제작 · 성과 ↗",open_desk.bind("shorts"),true)
		if key=="report":
			UI.button(content,"사업계획서 열기",open_report,true)
	else:
		UI.paragraph(content,["고객 문제와 경쟁사를 조사해요.","사업 모델과 위험을 검토해요.","적자 조건과 초기 비용을 계산해요.","승인한 예산 안에서 채널을 골라요.","모든 결과를 사업계획서로 모아요."][selected],UI.INK)
		if state=="failed":
			UI.paragraph(content,Results.brief(task.get("error",""),64),UI.BAD)
			UI.button(content,"오류 확인 · 재시도",open_retry,true)
	if api.mode==2 and api.id:
		var actions := UI.row(content,8)
		UI.button(actions,"상세 분석 ↗",open_desk.bind(key),true)
		UI.button(actions,"원문 출처 ↗",open_desk.bind("sources"))
		UI.label(content,"수요와 가격은 실제 계약 전 확인하세요.",14,UI.MUTED)

func open_retry() -> void:
	open_sheet("retry","중단된 업무")
	for task in api.tasks.values():
		if task.status == "failed":
			var index: int = world.ROLES.find(task.task_key)
			UI.paragraph(content,world.JOBS[maxi(0,index)],UI.MINT,19)
			UI.paragraph(content,str(task.get("error","중단됨")),UI.BAD)
	UI.paragraph(content,"완료된 업무는 저장돼 있습니다. LIVE 재시도에는 API 사용료가 발생할 수 있습니다.",UI.MUTED,15)
	UI.button(content,"중단된 단계부터 재시도",retry_task,true)
	UI.button(content,"진행 기록 보기 ↗",open_desk.bind("home"))

func retry_task() -> void:
	if api.status != "failed" or api.busy or api.syncing:
		return
	var token: int = api.generation
	await api.submit("retry",{})
	if token == api.generation and page == "retry" and not api.error:
		close_sheet()

func open_today() -> void:
	if api.id.is_empty() or api.mode != 2:
		return
	var token: int = api.generation
	if api.agenda.is_empty():
		await api.fetch_agenda(true)
		if token != api.generation:
			return
	open_sheet("today","오늘 할 일")
	fill_today()

func fill_today() -> void:
	var data: Dictionary = api.agenda
	last_agenda_state = str(data)
	UI.paragraph(content,str(data.get("shop_name")) if data.get("shop_name") else api.title,UI.MINT,19)
	if data.get("checked_at"):
		UI.paragraph(content,"오늘 운영 점검 기록 · "+str(data.checked_at).replace("T"," ").left(16),UI.MUTED,14)
	for active in data.get("active",[]):
		UI.paragraph(content,"진행 중 · "+str(active),UI.MINT,15)
	var items: Array = data.get("tasks",[])
	if items.is_empty():
		UI.paragraph(content,"지금 처리할 운영 업무가 없어요. 새 주문이나 재고 경고가 들어오면 표시합니다.",UI.MUTED,16)
	for item in items:
		UI.paragraph(content,str(item.title),UI.INK,17)
		UI.paragraph(content,str(item.detail),UI.MUTED,15)
		match item.target:
			"orders":
				UI.button(content,"주문 관리 ↗",prototype_link.bind("shop/manage#orders"))
			"stock":
				UI.button(content,"상품 · 재고 ↗",prototype_link.bind("shop/manage#products"))
			"retry_workflow":
				UI.button(content,"중단된 업무 이어가기",open_retry,true)
			"retry_build":
				if item.access:
					UI.paragraph(content,str(item.access),UI.MUTED,14)
				UI.button(content,"저장된 제작 이어가기",retry_delivery,true)
			"discover":
				UI.button(content,"아이디어 확정",open_choices,true)
			"finance":
				UI.button(content,"재무안 검토",open_finance_review,true)
	if data.get("storefront"):
		UI.button(content,"전체 쇼핑몰 운영 ↗",prototype_link.bind("shop/manage"))
	UI.button(content,"브라우저에서 오늘 할 일 ↗",open_desk.bind("home"))
	UI.button(content,"다시 점검",refresh_today)

func refresh_today() -> void:
	var token: int = api.generation
	await api.fetch_agenda(true)
	if token == api.generation and page == "today":
		open_today()

func retry_delivery() -> void:
	if api.busy or api.id.is_empty():
		return
	var token: int = api.generation
	var response: Dictionary = await api.request("development/retry",{"version":int(api.agenda.get("version",0))})
	if token != api.generation:
		return
	if response.has("fault"):
		toast(str(response.fault))
		return
	toast("저장된 웹 제작을 이어갑니다.")
	api.updated = ""
	await api.poll()
	await refresh_today()

func open_logs() -> void:
	open_sheet("logs","업무 기록")
	last_detail = ""
	fill_logs()

func fill_logs() -> void:
	if api.mode == 2 and api.id:
		UI.button(content,"담당자별 진행 상황 · 검색 기록 ↗",open_desk.bind("home"),true)
	if not api.logs:
		UI.label(content,"기록된 업무가 없습니다.",16,UI.MUTED)
	for log in api.logs:
		var row := UI.row(content)
		UI.label(row,log.created_at.substr(11,8)+" UTC",13,UI.MUTED)
		var text := UI.paragraph(row,log.message,UI.BAD if log.event_type=="task_failed" else UI.INK)
		text.size_flags_horizontal = SIZE_EXPAND_FILL

func open_operations() -> void:
	if api.mode != 2 or api.id.is_empty():
		toast("프로젝트를 시작하면 부서별 도구와 작업 상태가 표시됩니다.")
		return
	open_sheet("operations","총괄 · 부서별 업무 현황")
	var current_id: String = api.id
	var response: Dictionary = await api.request("operations")
	if page != "operations" or current_id != api.id:
		return
	if response.has("fault"):
		UI.paragraph(content,response.fault,UI.BAD)
		return
	UI.paragraph(content,"프로젝트의 실행 기록 기준 · 부서별 역할 5개",UI.MINT,15)
	for department in response.teams:
		UI.label(content,department.team+"팀",18,UI.MINT)
		for job in department.jobs:
			var status_label: String = "실행 대기" if job[2] == "approval" else STATES.get(job[2],"준비")
			UI.paragraph(content,str(job[0])+"  /  "+str(job[1])+"　·　"+status_label,UI.INK,15)
	UI.button(content,"새로고침",open_operations)
	UI.button(content,"도구와 검수 기록 열기 ↗",open_desk.bind("development"),true)

func open_finance_review() -> void:
	if not api.results.has("finance"):
		toast("재무 결과를 기다리는 중입니다.")
		return
	var flow: Dictionary = api.finance_flow
	if flow.is_empty():
		return
	open_sheet("finance_review","재무 대안 비교 · 승인")
	UI.button(content,"가정 확인 · 금액 수정 · 시나리오 비교 ↗",open_desk.bind("finance"),true)
	if flow.review.final.has("game"):
		var economics: Dictionary = flow.review.final.game
		var middle: Dictionary = economics.rows[1]
		UI.paragraph(content,"검증 전 가정 · 광고 %s + 아이템 %s · 일일 활성 사용자 %d명" % [UI.money(middle.ads),UI.money(middle.purchases),int(middle.dau)],UI.MINT,15)
		for scenario in economics.rows:
			Results.signed_money(content,scenario.label+" · 하루 %d명" % int(scenario.dau),scenario.profit)
		UI.paragraph(content,"광고 단가와 노출 횟수, 결제율, 서버비를 브라우저에서 바꿀 수 있어요.",UI.MUTED,14)
	UI.paragraph(content,"아래는 기존 제안입니다. 직접 수정한 금액은 브라우저에서 승인하세요.",UI.MUTED,14)
	var cards := UI.row(content)
	for choice in ["before","final"]:
		var card := UI.col(UI.panel(cards,UI.CARD,14),10)
		var option: Dictionary = flow.review[choice]
		var base: Dictionary = option.rows[2]
		var heading := "검토 전" if choice=="before" else "검토 후"
		if option.has("game") or str(option.option.name).contains("의류 판매 가정"):
			heading = "보수적 가정" if choice=="before" else "기준 가정"
		UI.label(card,heading,16,UI.MINT)
		UI.paragraph(card,Results.brief(option.option.name,17),UI.INK,17)
		Results.metric(card,"초기 자금",UI.money(option.option.startup))
		Results.metric(card,"DAU당 월 매출" if option.has("game") else "단가",UI.money(option.option.price))
		Results.metric(card,"일 활성 사용자" if option.has("game") else "월 고객",UI.quantity(option.option.customers,"명"))
		Results.metric(card,"월 매출",UI.money(base.revenue_krw))
		Results.metric(card,"월 비용",UI.money(base.cost_krw))
		Results.signed_money(card,"월 손익",base.profit_krw)
		Results.metric(card,"분기점",UI.quantity(base.break_even_customers,"명") if base.break_even_customers!=null else "도달 불가")
		Results.signed_money(card,"수요 30%",option.rows[0].profit_krw)
		if option.get("gap")==null or option.get("gap",0)>0:
			UI.label(card,"초기 자금 확인 필요" if option.get("gap")==null else UI.money(option.gap)+" 부족",14,UI.BAD)
		if not base.cost_krw or not option.option.unit:
			UI.label(card,"0원 항목 · 원가 확인 필요",14,"ffcc72")
		UI.paragraph(card,Results.brief(option.option.basis,35),UI.MUTED,14)
		UI.button(card,heading+" 승인",approve_finance.bind(choice,int(flow.approval_version)),choice=="final")
	if flow.get("approved") != null:
		UI.paragraph(content,"마케팅 재생성은 브라우저에서 재승인하세요.",UI.MUTED,14)
		UI.button(content,"기존 승인안 유지",approve_finance.bind("keep",int(flow.approval_version)))

func approve_finance(choice: String, version: int) -> void:
	if api.busy:
		return
	await api.approve_finance(choice,version)
	if not api.error and page == "finance_review":
		close_sheet()

func open_actuals() -> void:
	open_sheet("actuals","월 실적 입력")
	var fields: Dictionary = {}
	for item in [["month","월 (YYYY-MM)"],["customers","유료 고객 수"],["sales","실제 매출 (원)"],["fixed","실제 고정비 (원)"],["variable","실제 총 변동비 (원)"],["note","메모 (선택)"]]:
		UI.label(content,item[1],15)
		fields[item[0]] = UI.field(content,item[1]) if item[0] in ["month","note"] else UI.numeric(content,"0","명" if item[0]=="customers" else "원")
	UI.button(content,"실적 저장 · 재검토",send_actuals.bind(fields),true)

func send_actuals(fields: Dictionary) -> void:
	if api.busy:
		return
	var payload: Dictionary = {"month":UI.commit(fields.month),"note":UI.commit(fields.note)}
	for key in ["customers","sales","fixed","variable"]:
		var value := UI.number(fields[key])
		if value in ["","invalid"]:
			toast("실적에는 0 이상의 정수를 입력하세요.")
			return
		payload[key] = value.to_int()
	await api.submit_actual(payload)
	if not api.error and page == "actuals":
		close_sheet()

func open_dashboard() -> void:
	open_sheet("dashboard","분석 보드")
	var tabs := TabContainer.new()
	tabs.custom_minimum_size.y = 475
	tabs.size_flags_horizontal = SIZE_EXPAND_FILL
	content.add_child(tabs)
	var board := preload("res://Panels/Dashboard.gd").new()
	board.build(tabs,api)
	if api.mode == 2:
		var row := UI.row(content)
		UI.button(row,"근거 자료실 ↗",open_desk.bind("sources"))
		if api.status == "completed":
			UI.button(row,"쇼츠 스튜디오 ↗",open_desk.bind("shorts"),true)
			UI.button(row,"웹 데모",open_staff.bind(5))

func open_report() -> void:
	var result: Dictionary = api.results.report
	open_sheet("report","사업계획서 요약")
	UI.paragraph(content,Results.brief(result.data.title,48),UI.MINT,20)
	if api.mode == 2:
		UI.button(content,"사업계획서 · 근거 확인 / PDF 저장 ↗",open_desk.bind("report"),true)
		var links := UI.row(content)
		UI.button(links,"분석 보드",open_dashboard)
		UI.button(links,"90일 실행 목록 ↗",open_desk.bind("tasks"))
		UI.button(links,"쇼츠 스튜디오 ↗",open_desk.bind("shorts"))
	if api.results.has("finance"):
		var finance: Dictionary = api.results.finance.data
		var metrics := UI.row(content,12)
		for metric in [["월 매출 추정","revenue_krw",UI.MINT],["월 비용 추정","cost_krw","ffca76"],["월 영업손익 추정","profit_krw","a1baff"]]:
			var value = finance.get(metric[1])
			var card := UI.col(UI.panel(metrics,"282843",14),5)
			UI.label(card,metric[0],14,UI.MUTED)
			var color: String = UI.BAD if value!=null and value<0 else metric[2]
			UI.paragraph(card,UI.money(value),color,21)
	if api.mode == 2 and api.status == "completed" and not api.finance_flow.is_empty():
		UI.button(content,"월 실적 입력 · 재검토",open_actuals,true)
	Results.show_result(content,"report",result,api.results.research.data)
	if api.mode == 2:
		UI.button(content,"개발 부서 · 웹 데모",open_staff.bind(5))
	else:
		for section in result.data.sections:
			UI.paragraph(content,Results.brief(section.body,80),UI.MUTED,15)
func prototype_link(route: String) -> void:
	var shop_ready: bool = route.get_slice("#",0) in ["shop","shop/manage"] and (api.development.get("commerce",false) or api.agenda.get("storefront",false))
	if (api.status!="completed" and not shop_ready) or api.mode!=2 or not (api.base_url.begins_with("https://") or api.base_url.begins_with("http://")):
		toast("서버 연결과 프로젝트 완료 상태를 확인하세요.")
		return
	if OS.shell_open(api.base_url+"/projects/"+api.id.uri_encode()+"/"+route)!=OK:
		toast("브라우저를 열지 못했습니다.")

func developer_panel(parent: Node) -> void:
	if api.mode != 2:
		UI.paragraph(parent,"서버 연결에서 프로젝트를 진행하면 결과물을 만들 수 있어요.",UI.MUTED)
		UI.button(parent,"연결 설정",open_connection)
		return
	if api.status != "completed":
		if api.development.get("commerce",false):
			UI.button(parent,"고객 쇼핑몰 열기 ↗",prototype_link.bind("shop"),true)
			UI.button(parent,"상품 · 회원 · 주문 관리 ↗",prototype_link.bind("shop/manage"),true)
		UI.paragraph(parent,Results.brief(api.title,40),UI.MINT,18)
		UI.paragraph(parent,api.development.get("label","마케팅 완료 후 시작해요."))
		var progress := ProgressBar.new()
		progress.value = int(api.development.get("step",0))*10
		parent.add_child(progress)
		UI.paragraph(parent,"핵심 기능과 승인 가격으로 결과물을 제작하고 브라우저에서 확인해요.",UI.MUTED,15)
		return
	var root := UI.col(parent,10)
	UI.label(root,"결과물을 불러오는 중…",15,UI.MUTED)
	var pid: String = api.id
	var data: Dictionary = await api.request("development")
	if not is_instance_valid(root) or not root.is_inside_tree() or pid!=api.id:
		return
	UI.empty(root)
	if data.has("fault"):
		UI.paragraph(root,Results.brief(data.fault,90),UI.BAD)
		UI.button(root,"다시 연결",open_staff.bind(5))
		return
	UI.paragraph(root,Results.brief(data.name,38),UI.MINT,18)
	if data.get("commerce",false):
		UI.button(root,"고객 쇼핑몰 열기 ↗",prototype_link.bind("shop"),true)
		UI.button(root,"상품 · 회원 · 주문 관리 ↗",prototype_link.bind("shop/manage"),true)
	if api.server_kind == "LIVE":
		UI.button(root,"AI 개발실 · 새 기능 요청 ↗",open_desk.bind("development"),true)
	if data.get("status") == "unsupported":
		UI.paragraph(root,"제작 범위",UI.INK,18)
		UI.paragraph(root,data.message,UI.BAD,16)
		UI.paragraph(root,"사업계획서는 보고서에서 확인하세요.",UI.MUTED,15)
		return
	if not data.get("verified",false):
		UI.paragraph(root,data.get("message","사업계획서가 저장됐어요. 웹 제작 상태를 확인하세요."),UI.MUTED,16)
		UI.button(root,"제작 상태 · 재시도 ↗",open_desk.bind("development"),true)
		return
	Results.metric(root,"결과물  v%d" % int(data.version),"브라우저 검수 완료" if data.verified else "검수 필요")
	var screen := TextureRect.new()
	screen.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	screen.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	screen.custom_minimum_size.y = 183
	if data.preview:
		root.add_child(screen)
		load_preview(screen,pid)
	UI.paragraph(root," · ".join(data.scope),UI.INK,15)
	UI.label(root,"공개 전 로컬 실행 · 실제 거래 없음",14,UI.MUTED)
	var actions := UI.row(root,8)
	UI.button(actions,"웹사이트 실행 ↗",prototype_link.bind("prototype"),true)
	UI.button(actions,"소스 ZIP ↓",prototype_link.bind("development/source"))
	UI.button(root,"사입 자료 · 상품 관리 · 공개 ↗" if data.kind == "apparel" else "검수 내역 · 웹 공개 ↗",open_desk.bind("development"),true)
	if data.kind in ["collection","apparel","workspace","quiz","portfolio","custom"]:
		return
	var example := "예: 다크 모드로 변경해 줘"
	var help := "밝게 / 다크 모드 / 모바일 / 넓게 / 가격 동기화 / 목록 검색 추가·삭제"
	if data.has("rules"):
		example = "30초, 생명 3개, 초당 20점" if data.kind == "dodge" else ("45초, 생명 3개, 별당 20점" if data.kind == "runner" else "45초, 주문당 150점, 어려움")
		help = "시간 5~600초 · 기본 점수 1~1,000점 · 쉬움 / 보통 / 어려움"
		if data.kind in ["dodge","runner"]:
			help += " · 생명 1~5개 · 무제한"
		if data.kind == "idle":
			example = "전투 속도 2배, 골드 3배, 5층마다 보스"
			help = "전투 1~5배 · 골드 1~10배 · 2~20층마다 보스 · 쉬움 / 보통 / 어려움"
	var field := UI.field(root,example)
	UI.paragraph(root,help,UI.MUTED,13)
	var revise := Button.new()
	revise.text = "수정 요청"
	UI.decorate(revise)
	root.add_child(revise)
	revise.pressed.connect(func():
		if field.text.strip_edges().is_empty():
			toast("변경할 내용을 입력하세요.")
			return
		revise.disabled = true
		revise.text = "새 버전 검수 중…"
		world.people[5].set_work("running")
		var answer: Dictionary = await api.request("development/revise",{"request":field.text,"version":int(data.version)})
		if api.id!=pid:
			return
		world.people[5].set_work("completed")
		if not is_instance_valid(root) or not root.is_inside_tree():
			return
		if answer.has("fault"):
			toast(str(answer.fault))
			revise.disabled = false
			revise.text = "다시 요청"
		else:
			toast("결과물 v%d 준비 완료" % int(answer.version))
			open_staff(5))
	for entry in data.history.slice(0,3):
		UI.button(root,"v%d · " % int(entry.version)+Results.brief(entry.request,19)+" ↗",prototype_link.bind("prototype?version="+str(int(entry.version))))

func load_preview(screen: TextureRect, pid: String) -> void:
	var http := HTTPRequest.new()
	add_child(http)
	http.timeout = 12
	if http.request(api.base_url+"/projects/"+pid.uri_encode()+"/development/preview")!=OK:
		http.queue_free()
		return
	var response: Array = await http.request_completed
	http.queue_free()
	if is_instance_valid(screen) and response[1]==200:
		var picture := Image.new()
		if picture.load_png_from_buffer(response[3])==OK:
			screen.texture = ImageTexture.create_from_image(picture)

