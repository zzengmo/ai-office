extends RefCounted

# Only fixed identifiers are persisted. Never serialize prompts or project contents.
const TOPICS := ["설문","경쟁사","예산","촬영","보고서","커피","휴식","회의","노을","개발"]
const DRINKS := ["아메리카노","라떼","밀크티","녹차","홍차","콜드브루","카푸치노","에스프레소","유자차","캐모마일","물"]
const LIMIT := 40
var history := []
var drinks := ["","","","","",""]
var path: String
var saved := true

func _init(file_path := "user://staff_memory.json") -> void:
	path = file_path
	if path.is_empty() or not FileAccess.file_exists(path):
		return
	var file := FileAccess.open(path,FileAccess.READ)
	if not file or file.get_length() > 32768:
		return
	var data = JSON.parse_string(file.get_as_text())
	if not data is Dictionary or data.get("version") != 1:
		return
	var known = data.get("drinks")
	if known is Array and known.size() <= drinks.size():
		for i in known.size():
			if known[i] in DRINKS:
				drinks[i] = known[i]
	var items = data.get("history")
	if items is Array:
		for entry in items.slice(-LIMIT):
			if not entry is Array or entry.size() != 4 or entry[2] not in TOPICS:
				continue
			if valid_id(entry[0]) and valid_id(entry[1]) and entry[0] != entry[1]:
				if valid_id(entry[3]) and entry[3] < 3:
					history.append([int(entry[0]),int(entry[1]),entry[2],int(entry[3])])

func valid_id(value: Variant) -> bool:
	return (value is float or value is int) and value >= 0 and value < drinks.size() and floor(value) == value

func store() -> void:
	if path.is_empty():
		return
	var file := FileAccess.open(path,FileAccess.WRITE)
	saved = file != null
	if file:
		file.store_string(JSON.stringify({"version":1,"history":history,"drinks":drinks}))
		file.flush()
		saved = file.get_error() == OK

func remember(a: int, b: int, topic: String, variant: int) -> void:
	history.append([a,b,topic,variant])
	if history.size() > LIMIT:
		history.pop_front()
	store()

func recent(index: int, other := -1, topic := "") -> Dictionary:
	for i in range(history.size()-1,-1,-1):
		var event: Array = history[i]
		if index != event[0] and index != event[1]:
			continue
		var peer: int = event[1] if event[0] == index else event[0]
		if (other == -1 or peer == other) and (not topic or topic == event[2]):
			return {"peer":peer,"topic":event[2],"age":history.size()-1-i,"variant":event[3],"asked":event[0] == index}
	return {}

func affinity(a: int, b: int) -> float:
	var weight := 0.0
	for i in history.size():
		var event: Array = history[i]
		if (event[0] == a and event[1] == b) or (event[0] == b and event[1] == a):
			weight += pow(0.95,history.size()-1-i)
	return 1.0-exp(-0.45*weight)

func closest(index: int) -> int:
	var best := -1
	var score := 0.0
	for other in drinks.size():
		var value := affinity(index,other)
		if value > score:
			best = other
			score = value
	return best
