"""Optional live search + LLM adapter. It is never called in demo mode."""

from __future__ import annotations

import json
from backend import trace
import os
from datetime import datetime, timezone
from typing import Any, TypeVar
from urllib.parse import urlsplit

from pydantic import BaseModel

from backend.research.prompts import (
    DISCOVERY_SYSTEM_PROMPT,
    DISCOVERY_USER_PROMPT,
    RESEARCH_SYSTEM_PROMPT,
    RESEARCH_USER_PROMPT,
)
from backend.research.search import TavilySearch
from backend.shared.contracts import (
    AgentInput,
    AgentOutput,
    DiscoveryData,
    ResearchData,
    StageExecution,
    StageFailure,
    UsageRecord,
)
from backend.shared.usage import estimate_cost_usd

StructuredT = TypeVar("StructuredT", bound=BaseModel)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class ResearchAgent:
    def __init__(
        self,
        *,
        search: TavilySearch,
        openai_api_key: str,
    ) -> None:
        self.search_client = search
        self.openai_api_key = openai_api_key

    @classmethod
    def from_env(cls) -> "ResearchAgent":
        try:
            from dotenv import load_dotenv

            from pathlib import Path

            project_root = Path(__file__).resolve().parents[2]
            load_dotenv(project_root / ".env", override=False)
        except ImportError:
            pass
        openai_api_key = os.getenv("OPENAI_API_KEY")
        tavily_api_key = os.getenv("TAVILY_API_KEY")
        if not openai_api_key:
            raise RuntimeError("AI_OFFICE_DEMO_MODE=0일 때 OPENAI_API_KEY가 필요합니다.")
        if not tavily_api_key:
            raise RuntimeError("AI_OFFICE_DEMO_MODE=0일 때 TAVILY_API_KEY가 필요합니다.")
        return cls(
            search=TavilySearch(tavily_api_key),
            openai_api_key=openai_api_key,
        )

    def discover(self, agent_input: AgentInput) -> StageExecution:
        prompt = str(agent_input.input["prompt"])
        try:
            raw_sources = trace.search(self.search_client.search,
                f"한국 {prompt} 창업 아이디어 시장 고객 경쟁 서비스",
                max_results=6,
            )
        except Exception as error:
            raise RuntimeError(f"아이디어 후보 검색 실패: {error}") from error
        sources = self._format_sources(raw_sources, prefix="D")
        user_message = DISCOVERY_USER_PROMPT.format(
            prompt=prompt,
            sources_json=json.dumps(sources, ensure_ascii=False, indent=2),
        )
        parsed, records = self._structured_call(
            DiscoveryData,
            model_id=agent_input.model_id,
            reasoning_effort=agent_input.reasoning_effort,
            system_prompt=DISCOVERY_SYSTEM_PROMPT + " 입력에 명시된 업종과 필수 조작, 게임 장르, 제작할 제품을 후보 제목에서 유지한다. 각 후보 reason에 사례, 장점과 위험, 선택 조건을 제시하고 실제 관련 D번호만 연결한다. sources는 서버가 채우니 빈 배열로 둔다.",
            user_prompt=user_message,
        )
        data = parsed.model_dump(mode="json")
        data["sources"] = sources
        if not sources:
            data["limitations"].append("검색 결과가 없어 외부 근거 없이 후보를 작성했습니다.")
        return StageExecution(
            AgentOutput(
                summary="검색 근거와 한계를 표시한 아이디어 후보를 생성했습니다.",
                data=data,
            ),
            usage=records,
        )

    def research(self, agent_input: AgentInput) -> StageExecution:
        selected_idea = str(agent_input.input.get("selected_idea") or "")
        target_customer = str(agent_input.input.get("target_customer") or "")
        budget_krw = agent_input.input.get("budget_krw")
        discovery = agent_input.previous_results.get("discover", {}).get("data", {})
        selected_candidate = next(
            (
                candidate
                for candidate in discovery.get("candidates", [])
                if candidate.get("candidate_id") == agent_input.input.get("selected_candidate_id")
            ),
            {},
        )
        problem = str(selected_candidate.get("problem", ""))

        queries = [
            f"대한민국 {selected_idea} 시장 규모 고객 수요 통계",
            f"{selected_idea} 경쟁 서비스 가격 기능 비교",
            f"{target_customer} 창업 운영 어려움 공식 통계",
        ]
        from backend.finance.cost_search import plan as finance_queries
        queries.extend(finance_queries({"selected_idea": selected_idea})[1:])
        from backend.shared.topics import apparel, game_request
        sourcing = apparel(selected_idea) and not game_request(selected_idea)
        if sourcing:
            queries[:0] = [f"{selected_idea[:45]} 의류 도매몰 사업자 사입 최소주문 수량 단가 샘플 배송 교환 안내",
                           "동대문 의류 도매 플랫폼 소량 사입 서비스 이용 가이드 배송비 납기 반품"]
        raw_sources: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        failures = 0

        def collect(query):
            nonlocal failures
            try:
                rows = trace.search(self.search_client.search, query, max_results=5)
            except (OSError, RuntimeError):
                failures += 1
                return
            for item in rows:
                url = str(item.get("url", "")).strip()
                if url and url not in seen_urls and item.get("content") and item.get("title"):
                    seen_urls.add(url)
                    raw_sources.append(item)

        for query in queries:
            collect(query)
        if len(raw_sources) < 3:
            collect(f"{selected_idea} {target_customer} 이용자 조사 보고서 통계 site:go.kr")
        if failures and not raw_sources:
            raise RuntimeError("시장 근거 검색에 실패했습니다. 연결 상태를 확인하고 다시 시도하세요.")
        sources = self._format_sources(raw_sources[:35 if sourcing else 25], prefix="S")
        user_message = RESEARCH_USER_PROMPT.format(
            selected_idea=selected_idea,
            problem=problem or "검색으로 확인할 문제 가설",
            target_customer=target_customer or "사용자 미지정",
            budget_krw=budget_krw if budget_krw is not None else "미지정",
            sources_json=json.dumps(sources, ensure_ascii=False, indent=2),
        )
        parsed, records = self._structured_call(
            ResearchData,
            model_id=agent_input.model_id,
            reasoning_effort=agent_input.reasoning_effort,
            system_prompt=RESEARCH_SYSTEM_PROMPT + "\n초기 창업비, 월 고정비, 고객당 변동비 및 경쟁사 가격의 근거와 적용 조건을 구분한다. 각 claim은 한 가지 사실만 쓰고 관련 S번호만 연결한다. 시장규모, 수요, 불편, 가격, 성장 추세가 없으면 limitations에 쓴다. sources는 빈 배열로 둔다.",
            user_prompt=user_message,
        )
        data = parsed.model_dump(mode="json")
        data["sources"] = sources
        if failures:
            data["limitations"].append(f"시장 검색 중 {failures}건이 실패했습니다. 확보된 자료만 반영했습니다.")
        if not sources:
            data["limitations"].append("검색 근거가 없으므로 시장 주장은 검증되지 않았습니다.")
        return StageExecution(
            AgentOutput(
                summary="시장 근거와 경쟁 서비스를 확인하고 출처별로 정리했습니다.",
                data=data,
            ),
            usage=records,
        )

    @staticmethod
    def _format_sources(
        results: list[dict[str, Any]],
        prefix: str,
    ) -> list[dict[str, str]]:
        formatted = []
        for index, item in enumerate(results, start=1):
            url = str(item.get("url", "")).strip()
            title = str(item.get("title", "")).strip()
            evidence = str(item.get("content", "")).strip()
            if not url or not title or not evidence:
                continue
            try:
                parsed_url = urlsplit(url)
                if parsed_url.scheme not in {"https", "http"} or not parsed_url.hostname or parsed_url.username or any(c.isspace() for c in url):
                    continue
            except ValueError:
                continue
            trace.source(f"{prefix}{index}", item, title[:300], evidence[:3000])
            formatted.append(
                {
                    "source_id": f"{prefix}{index}",
                    "title": title[:300],
                    "url": url,
                    "evidence": evidence[:3000],
                    "retrieved_at": _utc_now(),
                }
            )
        return formatted

    def _structured_call(
        self,
        output_schema: type[StructuredT],
        *,
        model_id: str,
        reasoning_effort: str | None,
        system_prompt: str,
        user_prompt: str,
        attempts: int = 2,
        images: tuple[str, ...] = (),
    ) -> tuple[StructuredT, tuple[UsageRecord, ...]]:
        try:
            from langchain_core.prompts import ChatPromptTemplate
            from langchain_openai import ChatOpenAI
        except ImportError as error:
            raise RuntimeError(
                "실시간 조사에는 langchain-openai와 langchain-core가 필요합니다."
            ) from error

        options: dict[str, Any] = {
            "model": model_id,
            "api_key": self.openai_api_key,
            "max_retries": 0,
            "timeout": 120,
        }
        if reasoning_effort:
            options["reasoning_effort"] = reasoning_effort
        model = ChatOpenAI(**options).with_structured_output(
            output_schema,
            method="function_calling",
            include_raw=True,
        )
        prompt = ChatPromptTemplate.from_messages(
            [("system", system_prompt), ("human", "{user_prompt}")]
        )
        chain = prompt | model
        records = []
        for attempt in range(attempts):
            try:
                if images:
                    from langchain_core.messages import HumanMessage, SystemMessage
                    content = [{"type": "text", "text": user_prompt}]
                    content.extend({"type": "image_url", "image_url": {"url": image}} for image in images)
                    response = model.invoke([SystemMessage(content=system_prompt), HumanMessage(content=content)])
                else:
                    response = chain.invoke({"user_prompt": user_prompt})
            except Exception as error:
                records.append(UsageRecord(model_id=model_id, status="failed"))
                raise StageFailure(f"LLM 결과 생성 실패: {type(error).__name__}",
                                   usage=tuple(records)) from error
            parsed = response.get("parsed")
            metadata = getattr(response.get("raw"), "usage_metadata", None) or {}
            inputs = metadata.get("input_tokens")
            outputs = metadata.get("output_tokens")
            records.append(UsageRecord(
                model_id=model_id, status="completed" if parsed is not None else "failed",
                input_tokens=inputs, output_tokens=outputs,
                estimated_cost_usd=estimate_cost_usd(model_id, inputs, outputs),
            ))
            if parsed is not None:
                return parsed, tuple(records)
            if attempt == 0:
                user_prompt += "\n이전 응답의 구조가 잘못됐습니다. 필수 필드와 배열 형식을 확인해 다시 작성하세요."
        raise StageFailure("LLM 구조화 결과 검증 실패 · " + output_schema.__name__, usage=tuple(records))
