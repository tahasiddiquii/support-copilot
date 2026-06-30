"""Configuration.

Pydantic settings are unhashable, so we cache instances in a plain dict keyed by
name rather than using functools.lru_cache.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SUPPORT_", env_file=".env", extra="ignore")

    # Provider: "mock" (default, offline deterministic), "openai", or "anthropic".
    provider: str = "mock"
    model: str = "mock-small"

    # Governance: refunds at or below this auto-approve; above it require a human.
    refund_auto_approve_under: float = 100.0
    # Hard ceiling: a single refund may never exceed this, even with approval.
    refund_hard_cap: float = 2000.0

    # Retrieval: how many KB passages a specialist may ground on.
    kb_top_k: int = 3

    # Langfuse (optional). When keys are absent, tracing is a no-op.
    langfuse_enabled: bool = True
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "https://cloud.langfuse.com"


_CACHE: dict[str, Settings] = {}


def get_settings(name: str = "default") -> Settings:
    if name not in _CACHE:
        _CACHE[name] = Settings()
    return _CACHE[name]


def reset_settings(name: str = "default") -> None:
    _CACHE.pop(name, None)
