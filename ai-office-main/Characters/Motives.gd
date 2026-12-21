extends RefCounted

const PERSONALITY := ["호기심 많은 탐구형","차분한 계획형","꼼꼼한 집중형","활기찬 사교형","세심한 조율형","실험을 좋아하는 제작형"]
const SOCIAL := [0.80,0.45,0.20,0.95,0.60,0.52]
const FOCUS := [0.75,0.90,0.95,0.60,0.85,0.94]
const CURIOUS := [0.90,0.65,0.40,0.85,0.70,0.91]
var fatigue := [35.0,60.0,20.0,70.0,45.0,23.0]
var company := [58.0,39.0,27.0,65.0,51.0,43.0]
var interest := [50.0,42.0,55.0,37.0,48.0,69.0]
var desk_time := [0.0,0.0,0.0,0.0,0.0,0.0]
var rest_requested := [false,false,false,false,false,false]
var last := {}
var last_partner := {}

func tick(people: Array, active: Dictionary, dt: float) -> void:
	for i in people.size():
		if active.has(i):
			continue
		var working: bool = people[i].status == "running"
		desk_time[i] += dt
		fatigue[i] = minf(100,fatigue[i]+dt*(2.3 if working else 0.62))
		company[i] = minf(100,company[i]+dt*(0.45+SOCIAL[i]*0.93))
		interest[i] = minf(100,interest[i]+dt*(0.54+CURIOUS[i]*0.95))

func focus(i: int) -> int:
	return roundi(clampf(100*FOCUS[i]-fatigue[i]*0.4-company[i]*0.12,0,100))

func is_break(place: String) -> bool:
	return place in ["hall","lounge"]

# Utility is compared against staying at the desk. Extra time at the desk
# eventually outweighs repeated opportunities for more sociable colleagues.
func score(i: int, place: String, peer: int, memory, since_chat: float) -> float:
	var value := 0.0
	if is_break(place):
		value = fatigue[i]*(0.88 if place == "lounge" else 0.49) + company[i]*(0.25 if place == "lounge" else 0.55)
		if place == "lounge":
			value += 12.0
		if rest_requested[i]:
			value += 90.0
		if peer >= 0:
			value += SOCIAL[i]*16 + company[i]*0.27 + memory.affinity(i,peer)*18
			if last_partner.get(i,-1) == peer:
				value -= 22
			if since_chat < 12:
				value -= 35
		if place == "hall":
			value += minf(20.0,since_chat*0.7)
	else:
		value = interest[i]*0.91+CURIOUS[i]*14
		if i == 4 and memory.recent(i).get("topic") == "회의":
			value += 10
	if last.get(i) == place:
		value -= 23
	return value + desk_time[i]*1.25 - focus(i)*0.28

func satisfy(i: int, place: String, peer := -1) -> void:
	last[i] = place
	if is_break(place):
		fatigue[i] = maxf(0,fatigue[i]-(48 if place == "lounge" else 32))
		rest_requested[i] = false
	else:
		interest[i] = maxf(0,interest[i]-52)
		fatigue[i] = maxf(0,fatigue[i]-6)
	if peer >= 0:
		company[i] = maxf(0,company[i]-58)
		last_partner[i] = peer
	desk_time[i] = 0.0
