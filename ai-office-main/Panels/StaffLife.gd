extends VBoxContainer

const UI = preload("res://Panels/Kit.gd")
var world
var i: int
var state: Label
var bars := []
var values := []
var connection: Label
var memory_text: Label
var reply: Label
var earlier: VBoxContainer
var prior_input: Label
var prior_reply: Label
var question: Label
var input: LineEdit
var note: Label
var tick := 0.0

func setup(studio, index: int) -> void:
	world = studio
	i = index
	var needs = world.routines.needs
	size_flags_horizontal = SIZE_EXPAND_FILL
	add_theme_constant_override("separation",10)
	var card := UI.col(UI.panel(self,UI.CARD,14),9)
	var heading := UI.row(card)
	UI.label(heading,needs.PERSONALITY[i],17,world.COLORS[i],true)
	UI.label(heading,"●  현재 상태",13,UI.MINT)
	state = UI.paragraph(card,"",UI.INK,15)
	var stats := UI.row(card,14)
	for item in [["피로도","ffb386"],["집중도","90c7ff"],["대화 욕구","dfadff"]]:
		var column := UI.col(stats,5)
		var row := UI.row(column,3)
		UI.label(row,item[0],13,UI.MUTED,true)
		values.append(UI.label(row,"",14,item[1]))
		var bar := ProgressBar.new()
		bar.show_percentage = false
		bar.custom_minimum_size.y = 6
		bar.add_theme_stylebox_override("background",UI.style("14152d",3))
		bar.add_theme_stylebox_override("fill",UI.style(item[1],3))
		column.add_child(bar)
		bars.append(bar)

	var memories := UI.col(UI.panel(self,"23223e",13),6)
	var title := UI.row(memories)
	UI.label(title,"동료와의 기억",16,UI.INK,true)
	connection = UI.label(title,"",14,UI.MINT)
	memory_text = UI.paragraph(memories,"",UI.MUTED,15)

	var message := UI.col(UI.panel(self,"191930",14),6)
	earlier = UI.col(message,4)
	prior_input = UI.label(earlier,"",13,UI.MUTED,true)
	prior_reply = UI.paragraph(earlier,"",UI.MUTED,14)
	earlier.add_child(HSeparator.new())
	question = UI.label(message,"",14,UI.MUTED,true)
	question.custom_minimum_size.y = 21
	question.size_flags_vertical = SIZE_SHRINK_BEGIN
	reply = UI.paragraph(message,"",UI.INK,16)
	reply.custom_minimum_size.y = 47
	var suggestions := UI.row(self,6)
	for example in ["지금 뭐 해?", "잠깐 쉬어", "누구랑 친해?", "더 자세히"]:
		var button := UI.button(suggestions,example,send.bind(example),false,6)
		button.add_theme_font_size_override("font_size",14)
		button.custom_minimum_size.y = 34
		button.size_flags_horizontal = SIZE_EXPAND_FILL
	var row := UI.row(self,8)
	input = UI.field(row,world.NAMES[i]+"에게 말 걸기")
	input.max_length = 120
	input.text_submitted.connect(send)
	UI.button(row,"전송",func(): send(input.text),true)
	note = UI.paragraph(self,"",UI.MUTED,13)
	refresh_reply()
	update_state()

func send(raw: String) -> void:
	var text := raw.strip_edges()
	if not text:
		return
	world.routines.talk.ask(world,i,text)
	input.clear()
	input.grab_focus()
	refresh_reply()
	update_state()

func refresh_reply() -> void:
	var log: Array = world.routines.talk.exchanges.get(i,[])
	earlier.visible = log.size() > 1
	if earlier.visible:
		prior_input.text = "나   ·   "+log[0][0]
		prior_reply.text = log[0][1]
	question.text = "나   ·   "+log.back()[0] if log else world.NAMES[i]+"에게 물어보세요"
	question.tooltip_text = question.text
	reply.text = log.back()[1] if log else "‘난 라떼를 좋아해’라고 알려 주고, 나중에 ‘내 취향 기억해?’라고 물어보세요."

func _process(delta: float) -> void:
	if not is_visible_in_tree():
		return
	tick -= delta
	if tick <= 0:
		tick = 0.3
		update_state()

func update_state() -> void:
	var r = world.routines
	var needs = r.needs
	var memory = r.memory
	state.text = r.talk.status(world,i)
	var scores := [roundi(needs.fatigue[i]),needs.focus(i),roundi(needs.company[i])]
	for k in scores.size():
		bars[k].value = scores[k]
		values[k].text = str(scores[k])
	var event: Dictionary = memory.recent(i)
	if event:
		var name: String = world.NAMES[event.peer]
		connection.text = "%s  ·  친밀도 %d" % [name,roundi(memory.affinity(i,event.peer)*100)]
		memory_text.text = "최근 %s 씨와 %s 얘기를 나눴어요." % [name,event.topic]
	else:
		connection.text = ""
		memory_text.text = "동료와 대화를 마치면 여기에 기억이 쌓여요."
	note.text = "이 PC에 대화 주제와 음료 취향만 저장해요." if memory.saved else "저장할 수 없어 이번 실행 중에만 기억해요."
	if memory.drinks[i]:
		note.text += "  ·  "+memory.drinks[i]
