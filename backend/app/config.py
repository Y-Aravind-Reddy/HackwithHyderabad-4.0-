"""Runtime configuration, read exclusively from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    groq_base_url: str
    model_name: str
    fallback_model_name: str
    hindsight_api_key: str | None
    hindsight_base_url: str
    hindsight_timeout: float
    llm_timeout: float
    recall_limit: int


def _text(name: str, default: str) -> str:
    """Environment value, or the default when the variable is unset or empty."""
    return (os.getenv(name) or default).strip()


def _float(name: str, default: str) -> float:
    try:
        return float(_text(name, default))
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc


def _int(name: str, default: str) -> int:
    try:
        return int(_text(name, default))
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def load_settings() -> Settings:
    return Settings(
        groq_api_key=_text("GROQ_API_KEY", ""),
        groq_base_url=_text("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
        model_name=_text("MODEL_NAME", "openai/gpt-oss-120b"),
        fallback_model_name=_text("FALLBACK_MODEL_NAME", "qwen/qwen3-32b"),
        hindsight_api_key=_text("HINDSIGHT_API_KEY", "") or None,
        hindsight_base_url=_text("HINDSIGHT_BASE_URL", "http://localhost:8888").rstrip("/"),
        hindsight_timeout=_float("HINDSIGHT_TIMEOUT", "20"),
        llm_timeout=_float("LLM_TIMEOUT", "45"),
        recall_limit=_int("RECALL_LIMIT", "6"),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
