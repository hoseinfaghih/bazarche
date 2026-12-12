"""Runtime configuration, read from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

CATEGORIES: tuple[str, ...] = (
    "delivery",
    "payment",
    "refund",
    "product_quality",
    "account",
    "other",
)
SEVERITIES = ("low", "medium", "high")


@dataclass(frozen=True)
class Settings:
    llm_base_url: str | None
    llm_api_key: str | None
    llm_model: str
    llm_timeout_seconds: float
    llm_batch_size: int = 16
    llm_cache_path: Path | None = None
    llm_request_budget: int | None = None


def _optional(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


def get_settings() -> Settings:
    cache_path = _optional("LLM_CACHE_PATH")
    request_budget = _optional("LLM_REQUEST_BUDGET")
    return Settings(
        llm_base_url=_optional("LLM_BASE_URL"),
        llm_api_key=_optional("LLM_API_KEY"),
        llm_model=os.environ.get("LLM_MODEL", "").strip() or "gpt-4o-mini",
        llm_timeout_seconds=float(os.environ.get("LLM_TIMEOUT_SECONDS", "30")),
        llm_batch_size=int(os.environ.get("LLM_BATCH_SIZE", "16")),
        llm_cache_path=Path(cache_path).expanduser() if cache_path else None,
        llm_request_budget=int(request_budget) if request_budget is not None else None,
    )
