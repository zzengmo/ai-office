extends RefCounted

# Offline example-based intent classification. Korean syllable n-grams let
# endings and spacing vary without requiring an external tokenizer.
const EXAMPLES := {
	"hello":["안녕","안녕하세요","반가워","좋은 아침","하이","잘 지냈어"],
	"condition":["피곤해","피곤하지 않아","지쳤어","컨디션 어때","기분이 어때","오늘 어때","괜찮아","힘들어","집중 잘 돼","상태 알려줘"],
	"rest":["잠깐 쉬어","좀 쉬어도 돼","잠시 쉬었다 와","산책 다녀와","바람 좀 쐬고 와","휴식 좀 해","쉬자","커피 한 잔 할래","커피 마시고 와","좀 쉬는 게 어때"],
	"activity":["지금 뭐 해","뭐하는 중이야","뭐하고 있어","어디 가는 거야","어디 가","지금 뭐야","왜 거기 있어","왜 그래","왜"],
	"job":["하는 일이 뭐야","담당 업무가 뭐야","어떤 일을 해","업무 알려줘","무슨 일 해","직무가 뭐야","역할이 뭐야","자기소개 해줘"],
	"progress":["진행 상황 알려줘","일 다 했어","업무는 어때","어디까지 했어","진행률","프로젝트 상황","분석 끝났어","결과 나왔어"],
	"peer":["누구랑 친해","가장 친한 동료","친한 사람 있어","사이 어때","친밀도","누구랑 제일 가까워"],
	"history":["무슨 얘기 했어","아까 뭐라고 했어","누구랑 이야기했어","무슨 대화 나눴어","최근 대화","기억나는 대화 있어","아까 누구 만났어","그때 무슨 얘기 했지","전에 무슨 이야기 했어"],
	"forget":["내 취향 잊어줘","내가 좋아하는 음료 지워줘","음료 취향 삭제","취향 잊어"],
	"drink":["내가 뭘 좋아하지","내 취향 기억해","내가 좋아하는 커피는","내가 좋아하는 음료 기억해","내가 뭐 좋아해","내 음료 뭐였지","기억해","내가 좋아하는 게 뭐야"],
	"thanks":["고마워","수고했어","잘했어","감사합니다","파이팅","힘내"],
	"more":["좀 더 알려줘","그래서","그 다음은","그게 무슨 말이야","더 자세히","더 말해줘","그래서 뭐라고 했어","구체적으로"]
}
const MEMORY = preload("res://Characters/OfficeMemory.gd")
var examples := []
var cleaner := RegEx.new()

func _init() -> void:
	cleaner.compile("[^가-힣a-z0-9]")
	for intent in EXAMPLES:
		for text in EXAMPLES[intent]:
			examples.append([intent,features(normalize(text))])

func normalize(text: String) -> String:
	return cleaner.sub(text.to_lower(),"",true).replace("이야기","얘기").replace("커피한잔","커피").replace("까페","카페")

func features(text: String) -> Dictionary:
	var result := {}
	var norm := 0.0
	for n in [1,2,3]:
		for start in range(text.length()-n+1):
			var part := text.substr(start,n)
			if not result.has(part):
				var weight := 0.6 if n == 1 else 1.0
				result[part] = weight
				norm += weight*weight
	for part in result:
		result[part] /= sqrt(norm)
	return result

func contains_any(text: String, terms: Array) -> bool:
	for term in terms:
		if text.contains(term):
			return true
	return false

func nearest(text: String, corpus: Array, threshold := 0.34) -> String:
	var input := features(text)
	var best := "unknown"
	var score := threshold
	for example in corpus:
		var similarity := 0.0
		for key in example[1]:
			similarity += example[1][key]*input.get(key,0.0)
		if similarity > score:
			best = example[0]
			score = similarity
	return best

func parse(raw: String, names: Array) -> Dictionary:
	var text := normalize(raw)
	var peer := -1
	for i in names.size():
		if text.contains(names[i]):
			peer = i
			text = text.replace(names[i],"")
	var intent := nearest(text,examples)
	var drink := ""
	for option in MEMORY.DRINKS:
		if text.contains(option) and (option != "물" or contains_any(text,["물좋아","물마","물을","물로"])):
			drink = option
			break
	var negative := contains_any(text,["싫","안좋아","좋아하지않","안먹","안마셔","못마","말고","아니","마시지마","쉬지마","쉬면안","하지마"])
	var question := raw.contains("?") or contains_any(text,["너는","넌","좋아하니","좋아하시","좋아해도","좋아했","좋아할까","뭐","기억나","어떤","어때"])
	if contains_any(text,["잊어","지워","삭제"]) and contains_any(text,["취향","음료","커피"]):
		intent = "forget"
	elif negative and (drink or intent == "rest" or text.contains("쉬")) and not question:
		intent = "decline"
	elif drink and not question and contains_any(text,["좋아","선호","즐겨","마실래","기억해줘","내취향"]):
		intent = "preference"
	elif text.contains("친해") or text.contains("친한"):
		intent = "peer"
	elif text.contains("얘기") or text.contains("대화"):
		intent = "history"
	elif text.contains("피곤") and not text.contains("쉬"):
		intent = "condition"
	elif intent == "forget" or (intent == "drink" and not contains_any(text,["취향","기억","내가","내음료","내커피"])):
		intent = "unknown"
	elif intent == "rest" and not contains_any(text,["쉬","쉴","휴식","바람","산책","커피"]):
		intent = "unknown"
	return {"intent":intent,"peer":peer,"drink":drink}
