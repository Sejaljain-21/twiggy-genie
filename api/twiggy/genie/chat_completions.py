"""Talks with every model that speaks OpenAI's chat completions: Gemini, Groq and OpenRouter."""

import json
from functools import partial
from typing import Any

import openai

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

_PROVIDERS: dict[str, tuple[str, dict[str, Any]]] = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", {"reasoning_effort": "low"}),
    "groq": ("https://api.groq.com/openai/v1", {"reasoning_effort": "low"}),
    "openrouter": ("https://openrouter.ai/api/v1", {}),
}


def chat_completions(provider: str, name: str, key: str) -> StartTalk:
    url, extra = _PROVIDERS[provider]
    client = openai.AsyncOpenAI(base_url=url, api_key=key, timeout=TIMEOUT_SECONDS, max_retries=1)
    return partial(ChatCompletionsTalk, client, name, extra)


class ChatCompletionsTalk:
    def __init__(
        self,
        client: openai.AsyncOpenAI,
        name: str,
        extra: dict[str, Any],
        system: str,
        history: list[tuple[Role, str]],
        tools: list[ToolSpec],
    ) -> None:
        self.usage = Usage(model=name, input_tokens=0, output_tokens=0, cost_usd=0)
        self._client = client
        self._messages: list[Any] = [
            {"role": "system", "content": system},
            *({"role": role, "content": text} for role, text in history),
        ]
        self._request: dict[str, Any] = {
            "model": name,
            "tools": [
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
                }
                for t in tools
            ],
            "stream": True,
            "stream_options": {"include_usage": True},
            **extra,
        }

    async def ask(self, on_text: OnText) -> list[ToolUse]:
        text, calls, used, ended = "", [], None, None
        try:
            async for chunk in await self._client.chat.completions.create(messages=self._messages, **self._request):
                used = chunk.usage or used
                delta = chunk.choices[0].delta.to_dict() if chunk.choices else {}
                ended = chunk.choices[0].finish_reason if chunk.choices else ended
                if piece := delta.get("content"):
                    text += str(piece)
                    on_text(str(piece))
                _collect(calls, delta.get("tool_calls") or [])
            uses = [ToolUse(c["id"], c["function"]["name"], _arguments(c["function"])) for c in calls]
        except (openai.OpenAIError, KeyError, ValueError) as problem:  # it broke off, or a call is incomplete
            raise ModelFailed(type(problem).__name__) from problem
        if used:
            cached = (used.prompt_tokens_details and used.prompt_tokens_details.cached_tokens) or 0
            fresh = used.prompt_tokens - cached
            count_cost(self.usage, PRICES.get(self.usage.model), fresh, cached, 0, used.completion_tokens)
        if ended == "length":
            raise ModelFailed("cut off in the middle")
        # Sent back whole: Gemini puts a signature next to each call and refuses the next request without it.
        self._messages.append({"role": "assistant", "content": text or None} | ({"tool_calls": calls} if calls else {}))
        return uses

    def answer(self, results: list[tuple[ToolUse, str]]) -> None:
        self._messages += [{"role": "tool", "tool_call_id": use.id, "content": text} for use, text in results]


def _collect(calls: list[dict[str, Any]], pieces: Any) -> None:
    """Puts streamed tool calls back together. Some providers send a call whole, without its index or always with 0."""
    for piece in pieces:
        index = piece.pop("index", len(calls))
        if index >= len(calls) or piece.get("id") not in (None, "", calls[index]["id"]):
            calls.append(piece)
        else:
            call = calls[index]
            call["function"]["arguments"] += piece.get("function", {}).get("arguments") or ""


def _arguments(function: dict[str, Any]) -> dict[str, Any]:
    args = json.loads(function.get("arguments") or "{}")
    if not isinstance(args, dict):
        raise ValueError("arguments that are not an object")
    return args
