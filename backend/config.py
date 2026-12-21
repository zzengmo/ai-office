"""Load project-local API keys without replacing existing environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_api_keys():
    file = ROOT / ".env"
    if not file.is_file():
        file = ROOT / "AI_Jaemoo" / ".env"
    if not file.is_file():
        return
    for line in file.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        if name not in {"TAVILY_API_KEY", "OPENAI_API_KEY"}:
            continue
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(name, value)
