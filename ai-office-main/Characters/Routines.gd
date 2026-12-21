extends RefCounted

const Routes = preload("res://Handoff/Routes.gd")
var needs := preload("res://Characters/Motives.gd").new()
var memory := preload("res://Characters/OfficeMemory.gd").new()
var talk := preload("res://Dialogue/OfficeTalk.gd").new()
var exchange := {}
var think_in := 0.0

# The first two employees can reach the lounge from their own rooms.
const PLACES := [
	["lounge","board","hall"], ["lounge","board","hall"],
	["safe","hall"], ["camera","hall"], ["table","hall"], ["board","hall"]
]
const LABELS := {"board":"메모 확인","safe":"금고 확인","camera":"장비 확인",
	"table":"회의 준비","hall":"산책","lounge":"휴식"}

var active := {}
var ready_in := []
var next_departure := 0.0
var conversation := []
var since_chat := 22.0

func _init() -> void:
	for i in PLACES.size():
		ready_in.append(1.5 + 2.5*i + randf_range(0,1.2))
	ready_in.shuffle()

func label(index: int) -> String:
	if index in conversation:
		return "대화"
	var visit: Dictionary = active[index]
	return "복귀" if visit.stage == "return" else LABELS[visit.place]

func using_center() -> bool:
	for visit in active.values():
		if visit.place in ["table","hall"]:
			return true
	return false

func can_join(index: int, other: int) -> bool:
	var visit: Dictionary = active[other]
	if visit.stage not in ["walk","pause","act"]:
		return false
	if visit.place == "lounge":
		return index < 2
	if visit.place == "hall":
		return index == 4 or other == 4 or index%2 != other%2
	return false

func decide(world) -> void:
	var best_score := 48.0
	var destination := ""
	var candidate := -1
	for i in ready_in.size():
		if i in active or world.people[i].motion or ready_in[i] > 0:
			continue
		for place in PLACES[i]:
			var peer := -1
			if active:
				var other: int = active.keys()[0]
				if active[other].place == place:
					if not can_join(i,other):
						continue
					peer = other
			var score := needs.score(i,place,peer,memory,since_chat)+randf_range(-3,3)
			if score > best_score:
				best_score = score
				destination = place
				candidate = i
	if candidate >= 0:
		depart(world,candidate,destination)

func depart(world, index: int, place: String) -> void:
	var stops := Routes.visit(index,place)
	# The first arrival waits a moment for a colleague already walking over.
	for other in active:
		if active[other].place == place and active[other].stage == "act":
			active[other].timer = maxf(active[other].timer,3.0)
	active[index] = {"place":place,"stops":stops,"stage":"walk","timer":0.0}
	world.people[index].walk(stops,"stroll")
	next_departure = randf_range(2.1,4.0)

func go_back(person, visit: Dictionary, urgent: bool) -> void:
	if visit.stage == "return":
		if urgent:
			person.motion = "back"
		return
	visit.stage = "return"
	Routes.return_from(person,visit.stops,"back" if urgent else "stroll_back",randf_range(0.08,0.4))

func recall(world) -> void:
	if conversation:
		world.speaker = -1
		conversation.clear()
		exchange.clear()
	for index in active:
		go_back(world.people[index], active[index], true)

func meet(world) -> void:
	if active.size() != 2 or conversation or world.cooldown > 0 or world.speaker >= 0:
		return
	var pair := active.keys()
	var place: String = active[pair[0]].place
	if place not in ["lounge","hall"]:
		return
	for index in pair:
		var visit: Dictionary = active[index]
		if visit.place != place or visit.stage not in ["pause","act"]:
			return
	var a = world.people[pair[0]]
	var b = world.people[pair[1]]
	if a.position.distance_to(b.position) > 55:
		return
	a.sprite.flip_h = a.position.x > b.position.x
	b.sprite.flip_h = not a.sprite.flip_h
	if needs.company[pair[1]] > needs.company[pair[0]]:
		pair.reverse()
	conversation = pair
	since_chat = 0.0
	exchange = talk.encounter(pair,place,memory,needs,world.session=="completed")
	for index in pair:
		active[index].stage = "chat"
		world.people[index].motion = "listen"
	active[pair[0]].timer = randf_range(0.35,0.65)
	active[pair[1]].timer = 0.0

func chat(world, delta: float) -> void:
	var first = world.people[conversation[0]]
	var second = world.people[conversation[1]]
	var visit: Dictionary = active[first.role]
	var lines: Array = exchange.lines
	visit.timer -= delta
	if visit.timer > 0:
		return
	if visit.stage == "asking":
		first.motion = "listen"
		visit.timer = randf_range(0.3,0.65)
		visit.stage = "reply"
	elif visit.stage == "answering":
		memory.remember(first.role,second.role,exchange.topic,exchange.variant)
		needs.satisfy(first.role,visit.place,second.role)
		needs.satisfy(second.role,visit.place,first.role)
		exchange.clear()
		conversation.shuffle()
		var pause := randf_range(0.5,1.1)
		for index in conversation:
			world.people[index].motion = "listen"
			active[index].stage = "rest"
			active[index].timer = pause
			pause += randf_range(1.1,2.5)
		conversation.clear()
	else:
		var replying: bool = visit.stage == "reply"
		visit.stage = "answering" if replying else "asking"
		var speaker = second if replying else first
		speaker.motion = "talk"
		var line: String = lines[int(replying)]
		visit.timer = clampf(0.95+line.length()*0.09,1.95,3.3)
		world.say(speaker.role,line,visit.timer)

func advance(world, index: int, delta: float) -> void:
	var person = world.people[index]
	var visit: Dictionary = active[index]
	if person.path or index in conversation:
		return
	visit.timer -= delta
	if visit.timer > 0:
		return
	match visit.stage:
		"walk":
			person.motion = "pause"
			person.sprite.flip_h = person.position.x > 0 if visit.place in ["hall","table"] else index%2 == 0
			visit.stage = "pause"
			visit.timer = randf_range(0.35,0.8)
		"pause":
			visit.stage = "act"
			visit.timer = randf_range(2.2,3.8)
			match visit.place:
				"lounge":
					person.motion = "coffee"
					world.cue.emit("coffee")
				"hall":
					person.motion = ["read","pause"].pick_random()
				"table":
					person.motion = "read"
				_:
					person.motion = "inspect"
		"act":
			needs.satisfy(index,visit.place)
			person.motion = "read" if person.motion == "inspect" else "pause"
			visit.stage = "rest"
			visit.timer = randf_range(0.9,2.0)
		"rest":
			go_back(person,visit,false)
		"return":
			person.resume()
			active.erase(index)
			ready_in[index] = 1.0 if needs.rest_requested[index] else randf_range(6,11)+needs.focus(index)*0.05

func update(world, delta: float) -> void:
	needs.tick(world.people,active,delta)
	var free: bool = world.session in ["","completed"] and not world.pending and not world.gathering and not world.phase
	if not free and active:
		recall(world)
	for index in active.keys():
		advance(world,index,delta)
	if not free:
		return
	if conversation:
		chat(world,delta)
	else:
		meet(world)
	since_chat += delta
	next_departure -= delta
	think_in -= delta
	for i in ready_in.size():
		if not active.has(i):
			ready_in[i] -= delta
	if next_departure <= 0 and active.size() < 2 and think_in <= 0:
		think_in = 0.45
		decide(world)
