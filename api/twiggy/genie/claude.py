"""Talks with Claude, through Anthropic's own SDK."""

from functools import partial
from typing import Any

import anthropic

from twiggy.genie.models import (
    PRICES,
    TIMEOUT_SECONDS,
    ModelFailed,
    OnText,
    Role,
    StartTalk,
    ToolSpec,
    ToolUse,
    count_cost,
)
from twiggy.genie.views import Usage


def claude(name: str, key: str) -> StartTalk:
    client = anthropic.AsyncAnthropic(api_key=key, timeout=TIMEOUT_SECONDS, max_retries=1)
    return partial(ClaudeTalk, client, name)


class ClaudeTalk:
    def __init__(
        self,
        client: anthropic.AsyncAnthropic,
        name: str,
        system: str,
        history: list[tuple[Role, str]],
        tools: list[ToolSpec],
    ) -> None:
        self.usage = Usage(model=name, input_tokens=0, output_tokens=0, cost_usd=0)
        self._client = client
        self._messages: list[Any] = [{"role": role, "content": text} for role, text in history]
        self._request: dict[str, Any] = {
            "model": name,
            "max_tokens": 16_000,
            "output_config": {"effort": "low"},  # picking a dish is not a hard problem, and people are waiting
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "tools": [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools],
            "cache_control": {"type": "ephemeral"},
        }
        if not name.startswith("claude-haiku"):  # Haiku has no other model to hand a declined request to
            self._request |= {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}

    async def ask(self, on_text: OnText) -> list[ToolUse]:
        try:
            async with self._client.beta.messages.stream(messages=self._messages, **self._request) as stream:
                async for text in stream.text_stream:
                    on_text(text)
                reply = await stream.get_final_message()
        except (anthropic.AnthropicError, ValueError) as problem:
            raise ModelFailed(type(problem).__name__) from problem
        used = reply.usage
        cached, written = used.cache_read_input_tokens or 0, used.cache_creation_input_tokens or 0
        count_cost(self.usage, PRICES.get(self.usage.model), used.input_tokens, cached, written, used.output_tokens)
        if reply.stop_reason not in ("tool_use", "end_turn"):
            raise ModelFailed(f"stopped with {reply.stop_reason}")
        content = _to_keep(reply.content)
        self._messages.append({"role": "assistant", "content": content})
        return [ToolUse(b.id, b.name, dict(b.input)) for b in content if b.type == "tool_use"]

    def answer(self, results: list[tuple[ToolUse, str]]) -> None:
        said = [{"type": "tool_result", "tool_use_id": use.id, "content": text} for use, text in results]
        self._messages.append({"role": "user", "content": said})


def _to_keep(content: list[Any]) -> list[Any]:
    """When a model declines halfway, another one goes on from its words. What the first one was thinking or about to
    do is not part of the answer, and Anthropic refuses it on the next request."""
    handover = max((n for n, block in enumerate(content) if block.type == "fallback"), default=-1)
    return [block for n, block in enumerate(content) if n > handover or block.type in ("text", "fallback")]
