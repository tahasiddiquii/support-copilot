"""Observability — guarded Langfuse tracing.

Always records a local trace id (so offline runs and CI are deterministic); when
Langfuse keys are present it mirrors each turn as a trace using the current v3+ SDK
API (``start_as_current_span`` / ``score_current_trace``). Every call is feature-
detected and exception-guarded, so the absence of keys (or the SDK) is a no-op.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from typing import Any

from support_copilot.config import Settings


def _init_langfuse(settings: Settings) -> Any | None:
    # Only construct a client when real keys are present; otherwise stay a silent
    # no-op (the SDK would otherwise emit "disabled client" warnings on every call).
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    try:
        from langfuse import Langfuse

        return Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        )
    except Exception:
        return None


def _safe(obj: Any, method: str, /, **kwargs: Any) -> Any:
    fn = getattr(obj, method, None)
    if fn is None:
        return None
    try:
        return fn(**kwargs)
    except Exception:
        return None


class Span:
    def __init__(self, lf_span: Any | None) -> None:
        self._lf = lf_span

    def update(self, **kwargs: Any) -> None:
        if self._lf is not None:
            _safe(self._lf, "update", **kwargs)


class TraceHandle:
    def __init__(self, trace_id: str, client: Any | None) -> None:
        self.id = trace_id
        self._client = client

    @contextmanager
    def span(self, name: str, *, input: Any = None) -> Iterator[Span]:
        lf = None
        cm = None
        if self._client is not None:
            cm = _safe(self._client, "start_as_current_span", name=name, input=input)
            if cm is not None:
                with suppress(Exception):
                    lf = cm.__enter__()
        try:
            yield Span(lf)
        finally:
            if cm is not None:
                with suppress(Exception):
                    cm.__exit__(None, None, None)

    def score(self, name: str, value: float, comment: str | None = None) -> None:
        if self._client is not None:
            _safe(self._client, "score_current_trace", name=name, value=value, comment=comment)


class Tracer:
    def __init__(self, settings: Settings) -> None:
        self._client = _init_langfuse(settings) if settings.langfuse_enabled else None

    @property
    def active(self) -> bool:
        return self._client is not None

    @contextmanager
    def trace(self, name: str, *, input: Any = None, session_id: str | None = None) -> Iterator[TraceHandle]:
        trace_id = uuid.uuid4().hex
        cm = None
        if self._client is not None:
            cm = _safe(self._client, "start_as_current_span", name=name, input=input)
            if cm is not None:
                with suppress(Exception):
                    cm.__enter__()
                    _safe(self._client, "update_current_trace", session_id=session_id)
        try:
            yield TraceHandle(trace_id, self._client)
        finally:
            if cm is not None:
                with suppress(Exception):
                    cm.__exit__(None, None, None)
            _safe(self._client, "flush")
