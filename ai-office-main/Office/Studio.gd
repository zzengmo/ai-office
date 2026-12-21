extends "res://Camera/OfficeView.gd"

const Routes = preload("res://Handoff/Routes.gd")
const Lines = preload("res://Dialogue/Lines.gd")

const Employee = preload("res://Characters/Employee.gd")
const ROLES := ["research", "strategy", "finance", "marketing", "report", "development"]
const NAMES := ["하린", "도윤", "지호", "소이", "유진", "시우"]
const JOBS := ["기획·조사", "전략", "재무", "마케팅", "통합 보고", "개발"]
const COLORS := ["65edc6", "91caff", "ffcc72", "ff98b2", "d0b1ff", "66e5fb"]

var people := []
var tiles := []
var pending := []
var pair := []
var phase := ""
var delay := 0.0
var speaker := -1
var speech := ""
var cooldown := 2.4
var speaking_time := 0.0

var session := ""
var gathering := false
var routines := preload("res://Characters/Routines.gd").new()
var work_tick := 0.0
var lights := []
var displays := []
var time := 0.0
var handoff_page: Sprite2D
signal cue(key: String)

func _ready() -> void:
	y_sort_enabled = true
	for i in 6:
		tiles.append(load("res://Assets/floor%d.png" % i))
	for side in 2:
		for k in 20:
			prop("wall", -0.4, k, side)
		for k in [2, 5, 10, 17]:
			prop("window", -0.05, k, side)
		prop("books", 0.7, 14.8, side)
		prop("clock", 0, 12.2, side)
		prop("lamp", 4.7, 1.5, side)
		prop("plant", 1, 18.7, side)
		prop("board%d" % side, 0, 8, side)
		prop("board%d" % (side+2), 6.3, 17, side)
		prop("desk%d" % side, 2.4, 11.5, side)
		prop("desk%d" % (side+2), 8.2, 17.5, side)
		for k in [7, 8, 9, 13, 14, 15, 16, 17, 18, 19]:
			prop("divider", 6, k, side)
		for k in [0, 1, 2, 3, 5, 6]:
			prop("divider", 6.5, k, 1-side)
		for k in [0, 1, 2, 3, 6, 7]:
			prop("divider", 13, k, 1-side)
		for k in [16, 17, 18, 19]:
			prop("divider", 13, k, side)
		prop("plant", 5.3, 8, side)
		prop("lamp", 5.2, 15, side)
		prop("plant", 3.7, 18.4, side)
		prop("stool", 13.8, 17.4, side)
		prop("stool", 17.1, 19.1, side)
	prop("plant", 1.1, 1.1)
	prop("sofa", 1.1, 4)
	prop("coffee", 1, 4, 1)
	decorate_office()
	prop("meeting", 16, 16)
	var workstation := Sprite2D.new()
	workstation.texture = preload("res://Assets/desk1.png")
	workstation.scale = Vector2(0.78,0.78)
	workstation.position = Routes.seat(5)+Vector2(30,-1)
	workstation.flip_h = true
	workstation.modulate = Color("a9eaff")
	add_child(workstation)
	for i in ROLES.size():
		var person := Employee.new()
		person.setup(i)
		person.seat = Routes.seat(i)
		person.position = person.seat
		add_child(person)
		people.append(person)

func prop(asset: String, x: float, y: float, mirror := 0) -> void:
	var item := Sprite2D.new()
	item.texture = load("res://Assets/%s.png" % asset)
	item.position = Routes.iso(Vector2(y,x) if mirror else Vector2(x,y))
	item.flip_h = mirror == 1
	var bottom := 16
	if asset.begins_with("desk"):
		bottom = 24
	elif asset == "meeting":
		bottom = 36
	elif asset == "sofa":
		bottom = 23
	item.offset.y = bottom - item.texture.get_height() / 2.0
	add_child(item)

func _draw() -> void:
	draw_set_transform(Vector2(0,185),0,Vector2(1,0.46))
	draw_circle(Vector2.ZERO,295,Color("0d0c2455"))
	draw_set_transform(Vector2.ZERO)
	for step in [20, 16, 12, 8, 4, 0]:
		var shade: String = ["93647b","594461","463959","332e4a","292643","10142680"][step/4]
		var points := PackedVector2Array([Vector2(0,-8), Vector2(320,152), Vector2(0,312), Vector2(-320,152)])
		draw_colored_polygon(Transform2D(0, Vector2(0, step)) * points, Color(shade))
	for i in 20:
		for j in 20:
			draw_texture(tiles[zone(i,j)], Routes.iso(Vector2(i,j)) - Vector2(16,8))

	for side in [-1,1]:
		for k in 20:
			var pos := Vector2(side*16*k,313-k*8)
			draw_line(pos,pos+Vector2(16*side,-8),Color("ffd38b"),1)
			if k%2==1:
				draw_line(pos+Vector2(0,8),pos+Vector2(7*side,4.5),Color("ffb277"),2)
	for i in 4:
		var pad := Routes.seat(i)+Vector2(-10 if i%2==0 else 10,0)
		draw_set_transform(pad)
		var carpet := PackedVector2Array([Vector2(0,-27),Vector2(54,0),Vector2(0,27),Vector2(-54,0),Vector2(0,-27)])
		draw_colored_polygon(carpet,Color("33274928"))
		draw_polyline(carpet,Color("fff6c78c"),1.0)
	draw_set_transform(Vector2.ZERO)

func zone(i: int, j: int) -> int:
	var x := mini(i,j)
	var y := maxi(i,j)
	if x < 6 and y >= 7 and y < 13:
		return 1 if i < j else 2
	if x > 6 and x < 13 and y > 13:
		return 3 if i < j else 4
	return 5 if x >= 14 else 0

func select(index: int) -> void:
	for person in people:
		person.selected = index == person.role
		person.queue_redraw()

func decorate_office() -> void:
	for side in 2:
		prop("vending" if side else "books",0.8,6,side)
		prop("safe" if not side else "camera",7.5,14.6,side)
		prop("printer" if not side else "cabinet",3.2,16.3,side)
		for k in [2,5,10,17]:
			glow(Routes.iso(Vector2(k,0) if side else Vector2(0,k))-Vector2(0,25),0.94,"ff947644")
		for k in [Vector2(5.2,15),Vector2(4.7,1.5)]:
			var base := Routes.iso(Vector2(k.y,k.x) if side else k)
			glow(base-Vector2(0,32),0.9,"ffbf66bc")
			glow(base,1.0,"ffa35672",true)
	glow(Vector2(0,228),1.7,"bf85ff62",true)
	for i in 4:
		var center := Routes.seat(i)+Vector2(-32 if i%2==0 else 32,-28)
		var light := glow(center,0.65,COLORS[i])
		displays.append(light)
	handoff_page = Sprite2D.new()
	handoff_page.texture = preload("res://Assets/ui_doc.png")
	handoff_page.z_index = 3
	handoff_page.hide()
	add_child(handoff_page)

func glow(at: Vector2, amount: float, tint: String, floor_light := false) -> Sprite2D:
	var light := Sprite2D.new()
	light.texture = preload("res://Assets/glow.png")
	var blend := CanvasItemMaterial.new()
	blend.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	light.material = blend
	light.position = at
	light.modulate = Color(tint)
	light.scale = Vector2(amount,amount*(0.52 if floor_light else 1.0))
	light.z_index = 1
	add_child(light)
	if not floor_light:
		lights.append(light)
	return light

func update_ambience(delta: float) -> void:
	time += delta
	for i in lights.size():
		lights[i].self_modulate.a = 0.78 + 0.12*sin(time*2+i)
	for i in displays.size():
		var typing: bool = people[i].status=="running" and not people[i].motion
		displays[i].self_modulate.a = (0.46+0.22*sin(time*12)) if typing else 0.09
	work_tick -= delta
	if session == "running" and phase == "" and work_tick <= 0:
		for person in people:
			if person.status == "running" and not person.motion:
				cue.emit("typing")
				work_tick = 2.6
				if cooldown <= 0 and not pending:
					say(person.role, Lines.WORK[person.role],1.65)
				break

func clear() -> void:
	pending.clear()
	gathering = false
	session = ""
	cooldown = 2.5
	speaker = -1
	handoff_page.hide()
	routines.recall(self)
	pair.clear()
	phase = ""
	for person in people:
		person.status = "idle"
		if person.role not in routines.active:
			person.resume(true)

func sync_session(next: String, restoring: bool) -> void:
	if next != session and not restoring:
		if next in ["queued","running"] and session not in ["queued","running"]:
			cue.emit("start")
			cooldown = 0.4
		elif next=="failed":
			cue.emit("failed")
			pending.clear()
			gathering = false
		elif next=="completed":
			gathering = true
	session = next
	if session and session != "completed":
		routines.recall(self)

func enqueue(source: String, target: String) -> void:
	var sender := ROLES.find(source)
	var receiver := ROLES.find(target)
	if sender >= 0 and receiver >= 0 and sender != receiver:
		pending.append([sender, receiver])

func say(index: int, message: String, duration := 2.4) -> void:
	speaker = index
	speech = message
	speaking_time = duration
	cooldown = 7

func group_ready() -> bool:
	for index in pair:
		if people[index].path:
			return false
	return true

func start_meeting() -> void:
	gathering = false
	pair = range(people.size())
	for index in pair:
		var wait: float = [0.4,0.7,0.0,0.2,0.9,1.2][index]
		people[index].walk(Routes.meeting(index),"meeting",wait)
	phase = "assemble"

func is_gathered() -> bool:
	return phase in ["assemble","brief","applause","disperse"]

func animate_transfer(sender,receiver) -> void:
	var t := clampf(1.0-delay/1.2,0,1)
	handoff_page.visible = t>0.22 and t<0.95
	if handoff_page.visible:
		sender.motion = "receive"
	handoff_page.position = sender.position.lerp(receiver.position,t) - Vector2(0,20+sin(PI*t)*17)
	handoff_page.scale = Vector2.ONE*0.65
	handoff_page.rotation = (t-0.5)*0.7

func _process(delta: float) -> void:
	update_ambience(delta)
	speaking_time -= delta
	cooldown -= delta
	delay -= delta
	if speaking_time <= 0:
		speaker = -1
	routines.update(self,delta)
	if not phase:
		if routines.active:
			return
		if pending:
			speaker = -1
			pair = pending.pop_front()
			Routes.travel(people,pair,false)
			phase = "arrive"
		elif gathering:
			start_meeting()
		elif cooldown <= 0 and session in ["failed","completed","awaiting_confirmation"]:
			var person = people[0] if session!="completed" else people.pick_random()
			say(person.role,Lines.for_status(person.status))
		return
	if not group_ready():
		return
	var sender = people[pair[0]]
	var receiver = people[pair[1]]
	match phase:
		"arrive":
			sender.sprite.flip_h = sender.position.x > receiver.position.x
			receiver.sprite.flip_h = not sender.sprite.flip_h
			sender.motion = "send"
			receiver.motion = "receive"
			say(sender.role,Lines.SEND.pick_random(),1.15)
			delay = 1.2
			phase = "exchange"
		"exchange":
			animate_transfer(sender,receiver)
			if delay <= 0:
				cue.emit("handoff")
				sender.motion = "receive"
				receiver.motion = "send"
				say(receiver.role,Lines.RECEIVE.pick_random(),1)
				delay = 1.05
				phase = "leave"
		"leave":
			if delay <= 0:
				Routes.travel(people,pair,true)
				phase = "return"
		"assemble":
			for person in people:
				person.sprite.flip_h = person.position.x>0
			people[4].motion = "talk"
			say(4,"사업계획서가 완성됐어요!",2.25)
			cue.emit("meeting")
			delay = 2.3
			phase = "brief"
		"brief":
			if delay <= 0:
				for person in people:
					person.motion = "celebrate"
				say(0,"모두 수고하셨어요!",1.8)
				delay = 2.2
				phase = "applause"
		"applause":
			if delay <= 0:
				for index in pair:
					Routes.return_from(people[index],Routes.meeting(index),"back",index*0.21)
				phase = "disperse"
		"return","disperse":
			if phase == "disperse":
				routines.next_departure = randf_range(4.0,7.0)
			for index in pair:
				people[index].resume()
			phase = ""
			pair.clear()
