extends RefCounted

const Korean = preload("res://Dialogue/Korean.gd")
const Memory = preload("res://Characters/OfficeMemory.gd")
const JOBS := [
	"고객이 겪는 불편을 찾고 시장을 조사해요.",
	"경쟁사와 비교해서 우리 서비스의 강점을 정리해요.",
	"예산과 예상 매출을 따져서 손익을 계산해요.",
	"어디서 고객을 만나고 어떤 메시지를 전할지 고민해요!",
	"각 부서의 분석을 모아서 사업계획서로 정리해요.",
	"사업계획서에서 핵심 기능과 가격을 가져와 웹 데모를 만들어요."
]
const HELLO := ["반가워요! 궁금한 게 있으세요?", "안녕하세요. 같이 정리해 볼까요?", "안녕하세요. 숫자 얘기라면 환영이에요.", "안녕하세요! 오늘도 힘내 봐요.", "반가워요. 오늘도 잘 부탁해요.", "안녕하세요! 개발 담당 시우예요."]
const TOPIC_WORDS := {
	"설문":["설문","질문지"], "경쟁사":["경쟁사","다른 서비스"], "예산":["예산","비용"],
	"촬영":["촬영","사진"], "보고서":["보고서","초안"], "커피":["커피","한 잔"],
	"휴식":["쉬","스트레칭"], "회의":["회의","모일"], "노을":["노을","하늘"], "개발":["개발","웹","데모"]
}
# Each topic has two openings and a follow-up for a later encounter.
const OPENINGS := [
	["설문에 뭘 넣을까요?","질문지는 짧은 게 좋겠죠?","저번 설문 얘기 기억나요?"],
	["경쟁사는 어디부터 볼까요?","다른 서비스도 써 볼까요?","지난번 경쟁사 비교 말인데요."],
	["예산은 어디부터 볼까요?","줄일 만한 비용이 있을까요?","전에 얘기한 예산, 다시 볼까요?"],
	["다음 촬영은 어디서 하죠?","사진은 어떤 느낌이 좋을까요?","지난번 촬영 얘기 더 해 봐요."],
	["보고서는 어떻게 시작하죠?","초안은 어디에 둘까요?","지난번 보고서 얘기 기억나요?"],
	["커피는 어떻게 드세요?","따뜻한 커피 어떠세요?","저번에 마신 커피 어땠어요?"],
	["잠깐 눈 좀 쉬어 갈까요?","스트레칭 같이 할래요?","지난번처럼 잠깐 쉴까요?"],
	["다음 회의는 어디서 하죠?","어디서 모일까요?","전에 얘기한 회의 장소 있죠?"],
	["창밖 노을 보셨어요?","오늘 하늘 색이 예쁘네요.","저번에 본 노을 기억나요?"],
	["데모는 어디서 열어요?","첫 화면에 뭘 둘까요?","저번에 만든 데모 기억나요?"]
]
const REPLIES := [
	["가장 불편한 순간을 물어봐요.","네, 한 번에 하나씩 물어봐요.","네! 첫 질문부터 다듬어 볼까요?"],
	["비슷한 고객층부터 찾아봐요.","좋아요. 가입 과정부터 봐요.","네, 가격도 같이 비교해 봐요."],
	["매달 나가는 비용부터요.","고정비부터 확인해 볼게요.","네, 이번엔 항목별로 볼까요?"],
	["창가가 밝아서 좋겠어요!","자연광을 살려 보면 어때요?","좋아요! 창가에서 찍어 봐요."],
	["핵심 한 줄부터 써 봐요.","회의 탁자에 부탁해요.","네, 요약을 앞으로 옮겨 봐요."],
	["저는 연하게 마셔요.","좋아요. 향이 좋네요.","향이 좋아서 또 마시고 싶어요."],
	["좋아요. 멀리 좀 봐야겠어요.","좋아요. 어깨가 뻐근했어요.","네, 그때 한결 나아졌어요."],
	["아래쪽 큰 탁자에서요.","회의 탁자 쪽으로 가죠.","네, 큰 탁자 쪽이죠?"],
	["분홍빛이 참 예쁘네요.","창가에서 좀 더 보고 가요.","네! 오늘은 보랏빛이 더 짙어요."],
	["개발 부서에서 열어 보세요.","먼저 체험 버튼을 보여 주세요.","네, 다음엔 가격을 검토해 봐요."]
]
var korean := Korean.new()
var exchanges := {}
var context := {}
var questions := []

func _init() -> void:
	for topic in OPENINGS.size():
		for variant in OPENINGS[topic].size():
			var line := korean.normalize(OPENINGS[topic][variant])
			questions.append([str(topic*3+variant),korean.features(line)])

# NPCs and the staff panel use the same local question matcher.
func respond(text: String, index: int, needs) -> String:
	var match_id := korean.nearest(korean.normalize(text),questions,0.52)
	if match_id == "unknown":
		return ""
	var topic := floori(int(match_id)/3.0)
	var variant := int(match_id)%3
	if topic == 5 and variant == 0:
		return ["저는 라떼가 좋아요!","저는 연한 커피가 좋아요.","주로 아메리카노를 마셔요.","저는 달콤한 모카요!","따뜻한 커피가 좋아요.","저는 콜드브루요!"][index]
	if topic == 6 and needs.fatigue[index] > 60:
		return "마침 저도 좀 피곤했어요."
	return REPLIES[topic][variant]

func encounter(pair: Array, place: String, memory, needs, completed: bool) -> Dictionary:
	var a: int = pair[0]
	var b: int = pair[1]
	var past: Dictionary = memory.recent(a,b)
	var subject := 9 if b == 5 else b
	var topics := [subject,subject,6,7,8]
	if place == "lounge":
		topics.append_array([5,5,5])
	if completed:
		topics.append(4)
	if needs.fatigue[a] >= 70:
		topics.append(6)
	# Avoid the last office-wide topic and the last exchange for this pair.
	var choices := []
	for id in topics:
		if past and Memory.TOPICS[id] == past.topic:
			continue
		if memory.history and Memory.TOPICS[id] == memory.history.back()[2]:
			continue
		choices.append(id)
	var variant := randi_range(0,1)
	var topic: int = choices.pick_random()
	if past and past.age >= 1 and past.variant != 2 and (memory.affinity(a,b) < 0.48 or randf() < 0.4):
		topic = Memory.TOPICS.find(past.topic)
		variant = 2
	var question: String = OPENINGS[topic][variant]
	if a == 3 and variant != 2:
		question = "참, "+question
	var reply := respond(question,b,needs)
	if not reply:
		reply = REPLIES[topic][variant]
	return {"topic":Memory.TOPICS[topic],"variant":variant,"lines":[question,reply]}

func status(world, i: int) -> String:
	var routines = world.routines
	if i in routines.conversation:
		var peer: int = routines.conversation[1] if routines.conversation[0]==i else routines.conversation[0]
		return world.NAMES[peer]+" 씨와 "+routines.exchange.topic+" 얘기를 하고 있어요."
	if routines.active.has(i):
		var visit: Dictionary = routines.active[i]
		if visit.stage == "return":
			return "다시 제 자리로 가고 있어요."
		return {"hall":"머리도 식힐 겸 복도에 나왔어요.","board":"게시판에 새 메모가 있는지 보려고요.",
			"lounge":"커피 한 잔 마시면서 쉬려고요.","safe":"금고 쪽 서류를 확인하러 왔어요.",
			"camera":"촬영 장비를 살펴보고 있어요!","table":"다음 회의를 준비하고 있어요."}[visit.place]
	if world.is_gathered():
		return "다 같이 최종 보고서를 확인하고 있어요."
	if world.phase and i in world.pair:
		return "동료와 자료를 주고받고 있어요."
	match world.people[i].status:
		"running": return "지금은 "+world.JOBS[i]+" 업무에 집중하고 있어요."
		"queued": return "앞 단계가 끝나기를 기다리고 있어요."
		"completed": return "제 담당 업무는 마쳤어요."
		"failed","skipped": return "업무가 중단됐어요. 업무 기록을 확인해 주세요."
	if routines.needs.rest_requested[i]:
		return "다음에 잠깐 쉴 시간을 찾고 있어요."
	return "자리에서 다음 일을 준비하고 있어요."

func answer(world, i: int, raw: String) -> String:
	var r = world.routines
	var memory = r.memory
	var needs = r.needs
	var parsed := korean.parse(raw,world.NAMES)
	var intent: String = parsed.intent
	var peer: int = parsed.peer
	var follow := intent == "more" and context.has(i)
	if follow:
		match context[i].intent:
			"rest":
				if needs.rest_requested[i]:
					return "자리를 비울 수 있을 때 복도나 휴게 공간에서 쉬려고요."
				return status(world,i)
			"preference","drink","forget":
				return "기억한 음료는 %s예요. ‘내 취향 잊어줘’라고 하면 지울게요." % memory.drinks[i] if memory.drinks[i] else "아직 기억한 음료가 없어요."
			"job","progress": return status(world,i)
			"hello","thanks": return JOBS[i]
	# Follow-ups may refer to a specific colleague or topic.
	if intent == "history":
		for topic in TOPIC_WORDS:
			if korean.contains_any(raw,TOPIC_WORDS[topic]):
				parsed.topic = topic
				break
	if follow:
		intent = context[i].intent
		peer = context[i].peer
	elif intent not in ["unknown","decline","more"]:
		context[i] = parsed
	match intent:
		"hello": return HELLO[i]
		"thanks": return ["감사해요!","덕분에 힘이 나네요.","고맙습니다.","응원 고마워요!","함께해 주셔서 감사해요.","직접 써 보시고 알려 주세요!"][i]
		"job": return JOBS[i]
		"progress":
			if world.session == "completed":
				return "최종 사업계획서가 완성됐어요."
			if world.session == "awaiting_confirmation":
				return "아이디어를 확정하면 분석을 시작해요."
			if not world.session:
				return "아직 시작한 프로젝트가 없어요. "+JOBS[i]
			return status(world,i)
		"activity":
			if follow:
				return "지금은 집중도가 %d이고 피로도는 %d예요." % [needs.focus(i),roundi(needs.fatigue[i])]
			return status(world,i)
		"condition":
			if follow:
				return "피로도는 %d, 집중도는 %d 정도예요." % [roundi(needs.fatigue[i]),needs.focus(i)]
			if needs.fatigue[i] > 60:
				return "눈이 피곤해요. 잠깐 쉬면 좋겠어요."
			if needs.company[i] > 65:
				return "동료랑 잠깐 수다를 떨고 싶어요."
			return "아직 여유 있어요. "+status(world,i)
		"rest":
			if r.active.has(i) and needs.is_break(r.active[i].place) and r.active[i].stage != "return":
				return "지금 잠깐 쉬고 있어요. 챙겨 줘서 고마워요!"
			needs.rest_requested[i] = true
			r.ready_in[i] = minf(r.ready_in[i],1.0)
			return "고마워요. 하던 일을 마치고 잠깐 쉴게요." if world.session not in ["","completed"] or world.phase else "좋아요. 틈이 나면 잠깐 쉬고 올게요."
		"forget":
			memory.drinks[i] = ""
			memory.store()
			return "알려 주신 음료 취향을 지웠어요."
		"preference":
			memory.drinks[i] = parsed.drink
			memory.store()
			return "좋아하는 음료는 %s, 기억해 둘게요!" % parsed.drink
		"drink":
			if memory.drinks[i]:
				return "전에 %s 좋아한다고 하셨죠!" % memory.drinks[i]
			return "아직 못 들었어요. ‘난 라떼를 좋아해’처럼 알려 주세요."
		"decline":
			if parsed.drink:
				if parsed.drink == memory.drinks[i]:
					memory.drinks[i] = ""
					memory.store()
				return "알겠어요. %s 추천은 피할게요." % parsed.drink
			needs.rest_requested[i] = false
			return "알겠어요. 따로 쉬는 시간은 잡지 않을게요."
		"history","peer":
			if peer == i:
				peer = -1
			if peer < 0 and intent == "peer":
				peer = memory.closest(i)
			var subject: String = context[i].get("topic","")
			var event: Dictionary = memory.recent(i,peer,subject)
			if not event:
				if subject:
					return "아직 %s 얘기를 나눈 기억은 없어요." % subject
				return "아직 %s 씨와 나눈 얘기는 없어요." % world.NAMES[peer] if peer >= 0 else "아직 동료와 나눈 대화가 없어요."
			var name: String = world.NAMES[event.peer]
			context[i].peer = event.peer
			context[i].topic = event.topic
			if intent == "peer" and not follow:
				return "%s 씨와 %s. 최근엔 %s 얘기를 했어요." % [name,"꽤 친해졌어요" if memory.affinity(i,event.peer)>0.5 else "알아 가는 중이에요",event.topic]
			if follow:
				var opener: String = OPENINGS[Memory.TOPICS.find(event.topic)][event.variant]
				if (i if event.asked else event.peer) == 3 and event.variant != 2:
					opener = "참, "+opener
				return "%s 먼저 말했어요. “%s”" % ["제가" if event.asked else name+" 씨가",opener]
			return "%s 씨와 %s 얘기를 나눴어요." % [name,event.topic]
	var reply := respond(raw,i,needs)
	return reply if reply else "업무나 컨디션, 동료와 나눈 얘기를 물어봐 주세요."

func ask(world, index: int, text: String) -> void:
	var reply := answer(world,index,text)
	if not exchanges.has(index):
		exchanges[index] = []
	var log: Array = exchanges[index]
	log.append([text,reply])
	if log.size() > 2:
		log.pop_front()
