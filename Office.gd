extends Control

const UI = preload("res://Panels/Kit.gd")
const Results = preload("res://Panels/Results.gd")
const STATES := {"idle":"대기", "queued":"대기", "running":"업무 중", "completed":"완료",
	"skipped":"중단", "failed":"실패", "discovering":"탐색 중", "awaiting_confirmation":"선택 대기","":"준비"}
const MODES := ["시연 데이터","시연 데이터 · 조사 실패","서버 연결"]

@onready var world = $Studio
@onready var api = $Projects
var title: Label
var mode_button: Button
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
var toolbar: VBoxContainer
var zoom_label: Label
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
var customer: LineEdit
var budget: LineEdit
var model_rows := {}
var active_candidate := 0
var last_detail := ""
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
	resized.connect(layout)
	layout()
	refresh()

func _draw() -> void:
	var sky := preload("res://Assets/skyline.png")
	var factor := maxf(size.x/sky.get_width(),size.y/sky.get_height())
	draw_texture_rect(sky,Rect2(Vector2((size.x-sky.get_width()*factor)/2,0),sky.get_size()*factor),false)

func build_map_ui() -> void:
	for i in 5:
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
	mode_button = UI.button(row,"",open_connection)
	mode_button.add_theme_color_override("font_color",Color(UI.MINT))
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
	for i in 5:
		var part := UI.button(track,"",open_staff.bind(i),false,8)
		part.custom_minimum_size.y = 36
		part.size_flags_horizontal = SIZE_EXPAND_FILL
		part.tooltip_text = world.NAMES[i]+" · "+world.JOBS[i]+" 결과 보기"
		steps.append(part)
	run_text = UI.label(column,"",14,UI.MUTED,true)
	run_action = UI.button(line,"",run_clicked,true)
	var footer := UI.panel(self,"16172ed9",8,0)
	footer.set_anchors_and_offsets_preset(PRESET_BOTTOM_WIDE)
	footer.offset_top = -58
	var bottom := UI.row(footer,14)
	UI.icon(UI.button(bottom,"업무 기록",open_logs),"logs")
	latest = UI.label(bottom,"",15,UI.MUTED,true)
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
		"failed":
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
	toolbar.position = Vector2(width-86,size.y-350)
	world.layout(Rect2(0,78,width,size.y-236))
	position_sheet()
	notice.size.x = minf(780,size.x-60)
	notice.position = Vector2((size.x-notice.size.x)/2,86)

func position_sheet() -> void:
	if page.is_empty():
		return
	var side := page in ["staff","logs"]
	var width := 460 if side else (870 if page in ["report","choices"] else 680)
	var height := 520 if page=="connection" else 710
	sheet.size = Vector2(minf(width,size.x-44),size.y-160 if side else minf(height,size.y-120))
	sheet.position = Vector2(size.x-sheet.size.x-20,86) if side else (size-sheet.size)/2

func open_sheet(key: String, heading: String) -> void:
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
	layout()

func close_sheet() -> void:
	page = ""
	world.select(-1)
	sheet.hide()
	overlay.hide()
	layout()

func toast(text: String) -> void:
	message.text = text.left(230)
	notice_timer = 5
	notice.show()
	notice.size.y = 0

func reset_map() -> void:
	close_sheet()
	world.clear()
	shown_choices = false
	active_candidate = 0
	restoring_layout = false
	notice.hide()

func begin() -> void:
	var text := prompt.text.strip_edges()
	if text.is_empty():
		prompt.grab_focus()
		toast("궁금한 창업 주제나 질문을 입력하세요.")
	elif not api.models:
		open_connection()
	else:
		api.start(text)

func run_clicked() -> void:
	if api.error:
		api.poll()
	elif api.status == "awaiting_confirmation":
		open_choices()
	elif api.status in ["completed","failed"]:
		api.clear()
		prompt.grab_focus()
	else:
		for index in 5:
			if task_for(index).get("status")=="running":
				open_staff(index)
				return
		open_logs()

func task_for(i: int) -> Dictionary:
	if i == 0 and not api.tasks.has("research"):
		return api.tasks.get("discover",{})
	return api.tasks.get(world.ROLES[i],{})

func refresh() -> void:
	if api.restoring:
		restoring_layout = true
	world.sync_session(api.status,restoring_layout)
	title.text = api.title if api.title else "새 프로젝트"
	mode_button.text = "●  "+MODES[api.mode]
	stage.text = STATES.get(api.status,"") if api.id else ""
	entry.visible = api.id.is_empty()
	start_button.disabled = api.busy
	run_bar.visible = not entry.visible
	report.disabled = not api.results.has("report")
	latest.text = "직원을 클릭해 말을 걸거나 담당 업무를 확인해 보세요."
	if api.logs:
		latest.text = api.logs.back().message
	if api.results.has("report"):
		report.add_theme_color_override("font_color",Color(UI.MINT))
	else:
		report.remove_theme_color_override("font_color")
	var action := "업무 기록"
	var summary: String = STATES.get(api.status,"")
	for i in 5:
		var task := task_for(i)
		var state: String = task.get("status","idle")
		world.people[i].set_work(state,restoring_layout)
		update_step(i,state)
		if state == "running":
			action = "담당 직원"
		if state == "running" or state == "failed":
			summary = task.message if state=="running" else world.JOBS[i]+"  ·  "+(task.error if task.get("error") else task.message)
	if api.status=="discovering":
		steps[0].text = "●  아이디어 탐색"
	if not api.restoring:
		restoring_layout = false
	if api.status == "awaiting_confirmation":
		action = "아이디어 확인"
		summary = "아이디어를 선택하고 분석을 시작하세요."
	elif api.status in ["completed","failed"]:
		action = "새 프로젝트"
	if api.status == "completed":
		summary = "사업계획서가 완성됐어요."
	if api.error:
		latest.text = api.error
		action = "다시 연결"
	run_action.text = action
	run_action.disabled = api.busy
	run_text.text = "%s   %d%%   ·   %s" % [summary,api.progress,api.updated]
	if api.status == "awaiting_confirmation" and not shown_choices and api.results.has("discover") and not page and not api.syncing:
		open_choices()
	if page in ["staff","logs"] and not (page=="staff" and staff_life):
		var signature := str([api.tasks,api.logs.size(),api.usage,api.results.keys()])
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
	notice_timer -= delta
	if notice_timer <= 0:
		notice.hide()
	var reserved: Array[Rect2] = []
	for person in world.people:
		var feet: Vector2 = world.to_global(person.position)
		reserved.append(Rect2(feet-Vector2(15,45)*world.scale,Vector2(30,43)*world.scale))
	for i in 5:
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

func zoom_by(factor: float) -> void:
	world.magnify(factor,world.area.get_center())
	zoom_label.text = "%d%%" % roundi(world.zoom*100)

func home() -> void:
	zoom_by(0.1)

func _input(event: InputEvent) -> void:
	if event.is_action_pressed("ui_cancel"):
		close_sheet()
		get_viewport().gui_release_focus()
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and not event.pressed:
		if dragging and not moved and event.position.distance_to(pressed_at) < 6:
			pick_at(event.position)
		dragging = false
	elif event is InputEventMouseMotion and dragging:
		if event.position.distance_to(pressed_at) > 5:
			moved = true
		if moved:
			world.pan += event.relative
			world.layout(world.area)

func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed and not overlay.visible:
		match event.button_index:
			MOUSE_BUTTON_LEFT:
				pressed_at = event.position
				dragging = true
				moved = false
				get_viewport().gui_release_focus()
			MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN:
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
		api.configure(modes.selected,address),true)

func open_history() -> void:
	open_sheet("history","프로젝트")
	var target := content
	UI.button(content,"＋  새 프로젝트",func():
		prompt.clear()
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
		UI.label(row,item.created_at+"  ·  "+STATES.get(item.status,""),14,UI.MUTED,true)
		UI.button(row,"열기",api.restore.bind(item))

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
	UI.label(parent,"통합 보고   ·   모델 없이 저장된 결과를 조합합니다.",14,UI.MUTED)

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
		UI.paragraph(card,item.title,UI.MINT,18)
		UI.paragraph(card,item.target_customer,UI.INK,15)
		UI.paragraph(card,item.problem,UI.MUTED,15)
		UI.paragraph(card,item.reason,UI.MUTED,15)
		UI.paragraph(card,"근거  "+" · ".join(item.source_ids),UI.MUTED,14)
		if data.candidates.size() > 1:
			UI.button(card,"선택됨" if active_candidate==i else "선택",choose.bind(i),active_candidate==i)
	UI.label(content,"사업 주제",16)
	idea = UI.field(content,"주제를 입력하세요.")
	var row := UI.row(content)
	customer = UI.field(row,"대상 고객 (선택)")
	budget = UI.field(row,"초기 예산 (원, 선택)")
	var chosen: Dictionary = data.candidates[active_candidate]
	idea.text = chosen.title
	customer.text = chosen.target_customer
	UI.label(content,"직원 모델과 추론 강도",16,UI.MINT)
	model_controls(content)
	for limit in data.limitations:
		UI.paragraph(content,limit,UI.MUTED,14)
	Results.sources(content,data.sources)
	var action := UI.button(scroll.get_parent(),"확정하고 분석 시작  →",confirm,true)
	action.disabled = api.busy

func choose(index: int) -> void:
	store_models()
	var previous := budget.text
	active_candidate = index
	open_choices()
	budget.text = previous

func confirm() -> void:
	var value := budget.text.replace(",","").strip_edges()
	if not idea.text.strip_edges():
		toast("사업 주제를 입력하세요.")
		return
	if value and (not value.is_valid_int() or value.to_int() < 0 or value.length()>18):
		toast("예산은 0 이상의 원 단위 정수로 입력하세요.")
		return
	store_models()
	var chosen: Dictionary = api.results.discover.data.candidates[active_candidate]
	var token: int = api.generation
	await api.confirm(chosen.candidate_id,idea.text.strip_edges(),customer.text.strip_edges(),null if not value else value.to_int())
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
	var key: String = world.ROLES[selected]
	var task := task_for(selected)
	var state: String = task.get("status","idle")
	var box := UI.col(UI.panel(content),9)
	UI.paragraph(box,STATES.get(state,"대기")+"   "+task.get("message",""),UI.BAD if state=="failed" else world.COLORS[selected])
	if task.get("error") and task.error != task.message:
		UI.paragraph(box,task.error,UI.BAD)
	var model = task.get("model_id")
	if not model and not task:
		model = api.models.get(key,{}).get("model_id")
	UI.paragraph(box,"모델   "+("없음" if key=="report" else (model if model else "미실행")))
	if key != "report":
		var recorded := false
		for item in api.usage.get("usage",[]):
			if item.role == key:
				if item.model_id and item.model_id != model:
					UI.paragraph(box,item.model_id,UI.MUTED,14)
				Results.counts(box,item)
				recorded = true
		if not recorded:
			Results.counts(box,{})
	if api.results.has(key):
		UI.label(content,"업무 결과",18,world.COLORS[selected])
		Results.show_result(content,key,api.results[key],api.results.get("research",{}).get("data",{}))
	elif not task:
		UI.paragraph(content,["아이디어를 찾고 고객과 경쟁사를 조사합니다.","고객 가치와 수익 구조를 분석합니다.",
			"비용과 매출, 손익분기점을 계산합니다.","고객에게 도달할 채널과 예산을 설계합니다.",
			"네 부서의 결과를 사업계획서로 정리합니다."][selected],UI.MUTED)
	var received := []
	for item in api.logs:
		if item.event_type == "handoff" and item.task_key == key and api.results.has(item.source_task_key):
			var source: String = item.source_task_key
			if source in received:
				continue
			received.append(source)
			UI.paragraph(content,"받은 자료  ·  "+item.message,UI.MINT)
			UI.paragraph(content,api.results[source].summary)
			Results.sources(content,api.results[source].data.get("sources",[]))

func open_logs() -> void:
	open_sheet("logs","업무 기록")
	last_detail = ""
	fill_logs()

func fill_logs() -> void:
	if not api.logs:
		UI.label(content,"기록된 업무가 없습니다.",16,UI.MUTED)
	for log in api.logs:
		var row := UI.row(content)
		UI.label(row,log.created_at.substr(11,8)+" UTC",13,UI.MUTED)
		var text := UI.paragraph(row,log.message,UI.BAD if log.event_type=="task_failed" else UI.INK)
		text.size_flags_horizontal = SIZE_EXPAND_FILL

func open_report() -> void:
	var result: Dictionary = api.results.report
	open_sheet("report",result.data.title)
	if api.results.has("finance"):
		var finance: Dictionary = api.results.finance.data
		var metrics := UI.row(content,12)
		for metric in [["월 매출 추정","revenue_krw",UI.MINT],["월 비용 추정","cost_krw","ffca76"],["월 영업손익 추정","profit_krw","a1baff"]]:
			var value = finance.get(metric[1])
			var card := UI.col(UI.panel(metrics,"282843",14),5)
			UI.label(card,metric[0],14,UI.MUTED)
			var color: String = UI.BAD if value!=null and value<0 else metric[2]
			UI.paragraph(card,UI.money(value),color,21)
	Results.show_result(content,"report",result,api.results.research.data)
	UI.label(content,"전체 사용량",18,UI.MINT)
	Results.counts(content,api.usage.get("total",{}))
	for item in api.usage.get("usage",[]):
		var index: int = world.ROLES.find(item.role)
		var department: String = world.JOBS[index] if index>=0 else item.role
		UI.paragraph(content,department+"  ·  "+str(item.model_id))
		Results.counts(content,item)
