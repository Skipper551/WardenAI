"""Thin wrapper around the Anthropic SDK for the incident agent.

Holds the request settings in one place and records token usage and latency for
every call. Credentials come from ANTHROPIC_API_KEY (loaded from .env) or an
`ant auth login` profile.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Callable

import anthropic
from dotenv import load_dotenv

from .schemas import RunMetrics

# .env overrides the shell, so the team's hackathon key is used even if another key is exported.
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=True)

DEFAULT_MODEL = "claude-sonnet-5-5"
DEFAULT_EFFORT = "medium"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models with server-side refusal fallbacks (Haiku has none).
_FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2")


class ClaudeClient:
    def __init__(
        self,
        model: str | None = None,
        effort: str | None = None,
        max_tokens: int = 16_000,
        show_thinking: bool = True,
        client: anthropic.Anthropic | None = None,
    ):
        # AGENT_MODEL / AGENT_EFFORT in .env choose the model and its effort (low, medium, high, xhigh, max).
        self.model = model or os.environ.get("AGENT_MODEL") or DEFAULT_MODEL
        self.effort = effort or os.environ.get("AGENT_EFFORT") or DEFAULT_EFFORT
        self.max_tokens = max_tokens
        self.show_thinking = show_thinking
        # Streaming, so the read timeout is the longest silence between chunks, not the whole response.
        self._client = client or anthropic.Anthropic(
            max_retries=3, timeout=anthropic.Timeout(connect=10.0, read=120.0, write=60.0, pool=60.0))

    def create(
        self,
        *,
        system: str,
        tools: list[dict[str, Any]],
        messages: list[dict[str, Any]],
        metrics: RunMetrics,
        on_delta: Callable[[str, str], None] | None = None,
    ) -> Any:
        """One streamed Messages API call. Returns the final SDK message; records usage and latency.

        `on_delta(kind, text)` receives thinking and text as they are generated (kind is
        "thinking" or "text"), for live display.
        """
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "tools": tools,
            "messages": messages,
            # Effort is the depth control; Sonnet 5.5 and Opus 5.5 don't accept disabling thinking.
            "thinking": {"type": "adaptive", "display": "summarized" if self.show_thinking else "omitted"},
            "output_config": {"effort": self.effort},
            # Caches tools + system + conversation so far; each turn re-reads the previous prefix.
            "cache_control": {"type": "ephemeral"},
        }
        if self.model.startswith(_FALLBACK_MODELS):
            # If a safety classifier declines (security topics can trip the cyber classifier),
            # the API re-runs the request on a fallback model instead of returning a refusal.
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = "default"

        started = time.perf_counter()
        with self._client.beta.messages.stream(**kwargs) as stream:
            for event in stream:
                if on_delta and event.type == "content_block_delta":
                    if event.delta.type == "thinking_delta":
                        on_delta("thinking", event.delta.thinking)
                    elif event.delta.type == "text_delta":
                        on_delta("text", event.delta.text)
            response = stream.get_final_message()
        metrics.record_api_call(response.usage, (time.perf_counter() - started) * 1000)
        return response
