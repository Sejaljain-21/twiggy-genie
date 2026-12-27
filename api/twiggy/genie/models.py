"""The language models Genie can think with.

A Talk is one conversation with one model. ask() streams its words and returns the tools it wants to use, answer()
hands back what those tools said. Each provider keeps the transcript in its own format, because a reply has to go back
exactly as it came: it can carry signed reasoning that the provider checks. See claude.py and chat_completions.py.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from twiggy.genie.views import Usage
from twiggy.settings import Settings

TIMEOUT_SECONDS = 45

OnText = Callable[[str], None]
Role = Literal["user", "assistant"]


class ModelFailed(Exception):
    """The provider could not be reached, declined, or sent something we cannot use."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolUse:
    id: str
    name: str
    args: dict[str, Any]


class Talk(Protocol):
    usage: Usage

    async def ask(self, on_text: OnText) -> list[ToolUse]: ...

    def answer(self, results: list[tuple[ToolUse, str]]) -> None: ...


StartTalk = Callable[[str, list[tuple[Role, str]], list[ToolSpec]], Talk]
"""Takes the system prompt, the conversation so far and the tools."""


# ── What it costs ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Price:
    """US dollars for a million tokens, from the providers' price pages in December 2026."""

    input: float
    output: float
    cached: float

    def of(self, fresh: int, cached: int, written: int, output: int) -> float:
        """Writing to Claude's cache costs a quarter more than reading fresh input. Others do not charge for it."""
        return (fresh * self.input + written * self.input * 1.25 + cached * self.cached + output * self.output) / 1e6


PRICES = {
    "claude-opus-5-6": Price(4, 20, 0.20),
    "claude-sonnet-5-6": Price(2, 10, 0.10),
    "claude-haiku-5-5": Price(0.10, 0.50, 0.01),
    "anthropic/claude-haiku-5.5": Price(0.10, 0.50, 0.01),  # OpenRouter's name for it, at the same price
    "gemini-3.8-flash": Price(1.50, 7.50, 0.15),  # from 1 January 2027; half of that before, and free within limits
    "openai/gpt-oss-120b": Price(0.33, 0.71, 0.33),
    "openai/gpt-oss-20b": Price(0.17, 0.36, 0.17),
}


def count_cost(usage: Usage, price: Price | None, fresh: int, cached: int, written: int, output: int) -> None:
    usage.input_tokens += fresh + cached + written
    usage.output_tokens += output
    usage.cost_usd = (usage.cost_usd or 0) + price.of(fresh, cached, written, output) if price else None


def cost_or_more(usage: Usage) -> float:
    """For the daily limit. A model with a price we do not know counts like the dearest one we do."""
    if usage.cost_usd is not None:
        return usage.cost_usd
    return max(price.of(usage.input_tokens, 0, 0, usage.output_tokens) for price in PRICES.values())


# ── Choosing one ────────────────────────────────────────────────────────────

DEFAULTS = {
    "anthropic": "claude-sonnet-5-6",
    "gemini": "gemini-3.8-flash",
    "groq": "openai/gpt-oss-120b",
    "openrouter": "anthropic/claude-haiku-5.5",
}


@dataclass(frozen=True)
class Model:
    name: str
    talk: StartTalk


def pick_model(settings: Settings) -> Model | None:
    """The model named in GENIE_MODEL, or the default of the first provider with a key. None means simple rules."""
    if settings.genie_model == "rules":
        return None
    keys = {
        "anthropic": settings.anthropic_api_key,
        "gemini": settings.gemini_api_key,
        "groq": settings.groq_api_key,
        "openrouter": settings.openrouter_api_key,
    }
    provider, _, name = settings.genie_model.partition("/")
    if provider and not keys.get(provider):
        raise ValueError(f"GENIE_MODEL is {settings.genie_model}, but there is no API key for {provider}.")
    provider = provider or next((p for p, key in keys.items() if key), "")
    if not provider:
        return None
    name = name or DEFAULTS[provider]
    # Each SDK takes seconds to load, so only the one in use is loaded.
    if provider == "anthropic":
        from twiggy.genie.claude import claude

        return Model(name, claude(name, keys[provider]))
    from twiggy.genie.chat_completions import chat_completions

    return Model(name, chat_completions(provider, name, keys[provider]))
