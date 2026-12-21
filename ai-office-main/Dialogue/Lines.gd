extends RefCounted

const SMALL_TALK := {
	"idle": ["잠깐 커피 한 잔 할까요?", "오늘 회의실은 비어 있네요.", "책상을 좀 정리해야겠어요."],
	"running": ["자료를 정리하고 있어요.", "하나씩 살펴볼게요.", "잠시만 기다려 주세요."],
	"completed": ["결과를 저장했어요.", "정리가 끝났어요.", "결과를 확인해 보세요."],
	"failed": ["기록을 확인해 주세요.", "잠깐 문제가 생겼어요.", "작업을 멈췄어요."]
}
const SEND := ["자료 전달할게요.", "여기 정리한 내용이에요.", "다음 단계 부탁해요."]
const RECEIVE := ["잘 받았어요!", "이어서 살펴볼게요.", "자료 확인했어요."]

static func for_status(status: String) -> String:
	return SMALL_TALK.get(status, SMALL_TALK.idle).pick_random()


const WORK := [
	"조사 자료를 살펴보고 있어요.",
	"어떤 차별점이 있을까요?",
	"비용 항목을 확인할게요.",
	"고객에게 닿을 채널을 찾고 있어요.",
	"부서별 결과를 모을게요.",
	"데모 화면에 기능을 연결하고 있어요."
]
