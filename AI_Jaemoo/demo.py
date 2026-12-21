"""실제 LangChain을 실행하되 예시 응답만 사용하는 오프라인 데모."""
import json
from pathlib import Path
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from backend import strategy, finance


class ExampleModel(BaseChatModel):
    answer: dict
    tool_name: str

    @property
    def _llm_type(self):
        return "offline-example"

    def bind_tools(self, tools, **kwargs):
        if self.tool_name not in [t.name for t in tools]:
            raise ValueError("예제와 응답 형식이 다릅니다.")
        return self

    def _generate(self, messages, **kwargs):
        call = dict(name=self.tool_name, args=self.answer, id="example")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="", tool_calls=[call]))])


def sample():
    return json.loads(Path(__file__).with_name("sample.json").read_text(encoding="utf-8"))


def simulate(example, details=None):
    ctx = example["context"]
    def fake_search(query):
        return example["demo_search"][0 if "경쟁" in query else 1]
    first = strategy.run(ctx, model=ExampleModel(tool_name="Plan", answer={**example["strategy"], **example["extended"]}),
                         search=fake_search, details=details)
    second = finance.run({**ctx, "previous_results": {**ctx["previous_results"], "strategy": first}},
                         model=ExampleModel(tool_name="Finance", answer=example["finance"]), search_mode="off")
    return {"strategy": first, "finance": second}


if __name__ == "__main__":
    print("예시 데이터로 실행 중 · 외부 API 호출 없음")
    from backend.strategy.report import render
    details = {}
    results = simulate(sample(), details)
    report = render(results["strategy"], details, demo=True)
    Path(__file__).with_name("demo_strategy.md").write_text(report, encoding="utf-8")
    print(report)
    print(results["strategy"]["summary"])
    data = results["finance"]["data"]
    for item in data["fixed_costs"]:
        print(f"월 고정비 · {item['name']} {item['amount_krw']:,}원")
    print(f"고객당 변동비 {data['variable_cost_per_customer_krw']:,}원")
    print(results["finance"]["summary"])
    print(*data["limitations"], sep="\n")
    Path(__file__).with_name("demo_result.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("전체 결과는 demo_result.json에 저장했습니다.")
