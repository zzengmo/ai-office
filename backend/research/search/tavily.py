"""Small HTTP client for Tavily; the key is read from server environment only."""

from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class TavilySearch:
    endpoint = "https://api.tavily.com/search"

    def __init__(self, api_key: str, timeout_seconds: int = 25) -> None:
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    def search(self, query: str, max_results: int = 6) -> list[dict[str, Any]]:
        request_body = json.dumps(
            {
                "api_key": self.api_key,
                "query": query,
                "search_depth": "advanced",
                "max_results": max_results,
                "include_answer": False,
                "include_raw_content": "text",
            }
        ).encode("utf-8")
        request = Request(
            self.endpoint,
            data=request_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            raise RuntimeError(f"Tavily HTTP error {error.code}") from error
        except URLError as error:
            raise RuntimeError(f"Tavily connection failed: {error.reason}") from error
        if not isinstance(payload, dict):
            raise RuntimeError("Tavily returned an invalid response")
        results = payload.get("results") or []
        return [item for item in results if isinstance(item, dict)]

