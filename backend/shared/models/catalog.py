"""Planning model catalog. Account availability is deliberately not assumed."""

MODEL_CATALOG = [
    {"model_id":"gpt-4o-mini", "label":"GPT-4o mini", "reasoning_efforts":[]},
    {
        "model_id": "gpt-6-luna",
        "label": "GPT-6 Luna",
        "reasoning_efforts": ["low", "medium", "high"],
    },
    {
        "model_id": "gpt-6.2-sol",
        "label": "GPT-6.2 Sol",
        "reasoning_efforts": ["low", "medium", "high"],
    },
    {
        "model_id": "gpt-6.3-astra",
        "label": "GPT-6.3 Astra",
        "reasoning_efforts": ["low", "medium", "high"],
    },
    {
        "model_id": "gpt-5.4-mini-2026-03-17",
        "label": "GPT-5.4 mini",
        "reasoning_efforts": ["low", "medium"],
    },
]
MODEL_IDS = {item["model_id"] for item in MODEL_CATALOG}
EFFORTS_BY_MODEL = {
    item["model_id"]: set(item["reasoning_efforts"])
    for item in MODEL_CATALOG
}

