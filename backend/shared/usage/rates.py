"""Optional cost estimate using caller-supplied current price rates."""

from __future__ import annotations

import json
import math
import os
from typing import Any


def estimate_cost_usd(
    model_id: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> float | None:
    """Estimate USD only when tokens and explicit per-million rates are available.

    AI_OFFICE_MODEL_RATES_JSON is an object keyed by model ID, for example:
    {"model-id": {"input_per_million_usd": 1.0, "output_per_million_usd": 2.0}}
    Prices are supplied by the operator after checking the active API account.
    """
    if input_tokens is None or output_tokens is None:
        return None
    try:
        configured: Any = json.loads(os.getenv("AI_OFFICE_MODEL_RATES_JSON", "{}"))
        if not isinstance(configured, dict):
            return None
        rates = configured.get(model_id)
        if not isinstance(rates, dict):
            return None
        input_rate = float(rates["input_per_million_usd"])
        output_rate = float(rates["output_per_million_usd"])
        if (
            not math.isfinite(input_rate)
            or not math.isfinite(output_rate)
            or min(input_rate, output_rate) < 0
        ):
            return None
    except (TypeError, ValueError, KeyError, json.JSONDecodeError):
        return None
    cost = (input_tokens * input_rate + output_tokens * output_rate) / 1_000_000
    return round(cost, 10)

