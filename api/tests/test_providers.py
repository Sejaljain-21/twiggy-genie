"""The two adapters for language models, against streams as the providers' documentation shows them."""

import json
from typing import Any

import anthropic
import httpx2
import openai
import pytest

from twiggy.genie.chat_completions import ChatCompletionsTalk
from twiggy.genie.claude import ClaudeTalk
from twiggy.genie.models import ModelFailed, Price, ToolSpec, pick_model
from twiggy.settings import Settings

TOOLS = [ToolSpec("search_restaurants", "Find food.", {"type": "object", "properties": {"query": {"type": "string"}}})]


class Provider:
    """Answers each request with the next stream, and keeps what was sent."""

    def __init__(self, *streams: str) -> None:
        self.streams, self.sent = list(streams), []

    def client(self) -> httpx2.AsyncClient:
        def handle(request: httpx2.Request) -> httpx2.Response:
            self.sent.append(json.loads(request.content))
            return httpx2.Response(200, text=self.streams.pop(0), headers={"content-type": "text/event-stream"})

        return httpx2.AsyncClient(transport=httpx2.MockTransport(handle))


# ── Claude ──────────────────────────────────────────────────────────────────


def claude_stream(*blocks: dict[str, Any], stop: str = "end_turn") -> str:
    usage = {"input_tokens": 40, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 2000}
    head = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "content": []}
    events: list[dict[str, Any]] = [
        {"type": "message_start", "message": head | {"stop_reason": None, "usage": usage | {"output_tokens": 1}}}
    ]
    for index, block in enumerate(blocks):
        start, deltas = dict(block), []
        match block["type"]:
            case "text":
                start["text"], half = "", len(block["text"]) // 2
                deltas = [{"type": "text_delta", "text": t} for t in (block["text"][:half], block["text"][half:])]
            case "tool_use":
                start["input"], written = {}, json.dumps(block["input"])
                deltas = [{"type": "input_json_delta", "partial_json": p} for p in ("", written[:9], written[9:])]
            case "thinking":
                start |= {"thinking": "", "signature": ""}
                deltas = [{"type": "signature_delta", "signature": block["signature"]}]
        events.append({"type": "content_block_start", "index": index, "content_block": start})
        events += [{"type": "content_block_delta", "index": index, "delta": delta} for delta in deltas]
        events.append({"type": "content_block_stop", "index": index})
    events += [
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop, "stop_sequence": None},
            "usage": {"output_tokens": 89},
        },
        {"type": "message_stop"},
    ]
    return "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)


def text(words: str) -> dict[str, Any]:
    return {"type": "text", "text": words}


def tool_use(id: str, query: str) -> dict[str, Any]:
    return {"type": "tool_use", "id": id, "name": "search_restaurants", "input": {"query": query}}


THINKING = {"type": "thinking", "thinking": "", "signature": "EqQBCgIYAhIM1gbcDa9GJwZA2b3hGgxB"}
HANDOVER = {
    "type": "fallback",
    "from": {"model": "claude-opus-5-6"},
    "to": {"model": "claude-opus-4-8"},
    "trigger": {"type": "refusal", "category": "cyber"},
}


def talk_to_claude(provider: Provider, name: str = "claude-opus-5-6") -> ClaudeTalk:
    client = anthropic.AsyncAnthropic(api_key="test", http_client=provider.client(), max_retries=0)
    return ClaudeTalk(client, name, "You are Genie.", [("user", "a dosa")], TOOLS)


async def test_claude_uses_a_tool_and_then_answers():
    provider = Provider(
        claude_stream(THINKING, text("Let me look."), tool_use("toolu_1", "dosa"), stop="tool_use"),
        claude_stream(text("Here is one.")),
    )
    talk, heard = talk_to_claude(provider), []
    (use,) = await talk.ask(heard.append)
    assert (use.name, use.args) == ("search_restaurants", {"query": "dosa"})
    talk.answer([(use, '{"ok": true}')])
    assert await talk.ask(heard.append) == []
    assert "".join(heard) == "Let me look.Here is one."

    first, second = provider.sent
    assert first["output_config"] == {"effort": "low"}
    assert first["fallbacks"] == "default"
    assert not {"temperature", "tool_choice", "thinking"} & first.keys(), "Claude Opus 5.6 refuses these"
    _, said, answered = second["messages"]
    assert [block["type"] for block in said["content"]] == ["thinking", "text", "tool_use"]
    assert said["content"][0]["signature"] == THINKING["signature"], "it has to go back exactly as it came"
    assert answered["content"] == [{"type": "tool_result", "tool_use_id": "toolu_1", "content": '{"ok": true}'}]


async def test_what_claude_costs():
    talk = talk_to_claude(Provider(claude_stream(text("Hi.")), claude_stream(text("Hi."))))
    for _ in range(2):
        await talk.ask(lambda _: None)
    assert (talk.usage.input_tokens, talk.usage.output_tokens) == (2 * 3040, 2 * 89)
    each = (40 * 4 + 1000 * 4 * 1.25 + 2000 * 0.20 + 89 * 20) / 1_000_000
    assert talk.usage.cost_usd == pytest.approx(2 * each)


async def test_after_a_handover_only_the_second_model_counts():
    """When Claude Opus declines halfway, another Claude goes on. What the first one wanted to do is not done."""
    provider = Provider(
        claude_stream(
            THINKING,
            text("Let me"),
            tool_use("toolu_old", "x"),
            HANDOVER,
            tool_use("toolu_new", "dosa"),
            stop="tool_use",
        ),
        claude_stream(text("Done.")),
    )
    talk = talk_to_claude(provider)
    uses = await talk.ask(lambda _: None)
    assert [use.id for use in uses] == ["toolu_new"]
    talk.answer([(uses[0], "{}")])
    await talk.ask(lambda _: None)
    assert [block["type"] for block in provider.sent[1]["messages"][1]["content"]] == ["text", "fallback", "tool_use"]


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "schema_enforcement_failed"])
async def test_an_unfinished_answer_from_claude_runs_no_tools(stop):
    with pytest.raises(ModelFailed):
        await talk_to_claude(Provider(claude_stream(tool_use("toolu_1", "x"), stop=stop))).ask(lambda _: None)


async def test_claude_breaks_down_in_the_middle():
    whole = claude_stream(text("Let me look."))
    error = {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}
    broken = whole[: whole.index("event: content_block_stop")] + f"event: error\ndata: {json.dumps(error)}\n\n"
    with pytest.raises(ModelFailed):
        await talk_to_claude(Provider(broken)).ask(lambda _: None)


async def test_haiku_has_no_model_to_hand_over_to():
    provider = Provider(claude_stream(text("Hi.")))
    await talk_to_claude(provider, "claude-haiku-5-5").ask(lambda _: None)
    assert "fallbacks" not in provider.sent[0]


# ── Everyone else ───────────────────────────────────────────────────────────


def chunks(*deltas: dict[str, Any]) -> str:
    used = {"prompt_tokens": 900, "completion_tokens": 30, "total_tokens": 930}
    head = {"id": "c1", "object": "chat.completion.chunk", "created": 1, "model": "m"}
    lines = [head | {"choices": [{"index": 0, "delta": delta, "finish_reason": None}]} for delta in deltas]
    lines.append(head | {"choices": [], "usage": used | {"prompt_tokens_details": {"cached_tokens": 400}}})
    return "".join(f"data: {json.dumps(line)}\n\n" for line in lines) + "data: [DONE]\n\n"


def talk_to(provider: Provider, name: str = "gemini-3.8-flash") -> ChatCompletionsTalk:
    client = openai.AsyncOpenAI(api_key="test", http_client=provider.client(), max_retries=0)
    return ChatCompletionsTalk(client, name, {"reasoning_effort": "low"}, "You are Genie.", [("user", "a dosa")], TOOLS)


async def test_calls_that_arrive_in_pieces():
    def piece(index: int, arguments: str, **first: object) -> dict[str, Any]:
        function = {"arguments": arguments} | ({"name": "search_restaurants"} if first else {})
        return {"tool_calls": [{"index": index, "function": function} | first]}

    provider = Provider(
        chunks(
            {"role": "assistant", "content": "Let me "},
            {"content": "look."},
            piece(0, "", id="call_a", type="function"),
            piece(0, '{"que'),
            piece(0, 'ry": "dosa"}'),
            piece(1, '{"query": "vada"}', id="call_b", type="function"),
        ),
        chunks({"content": "Here."}),
    )
    talk, heard = talk_to(provider), []
    uses = await talk.ask(heard.append)
    assert [(use.id, use.args) for use in uses] == [("call_a", {"query": "dosa"}), ("call_b", {"query": "vada"})]
    talk.answer([(use, "{}") for use in uses])
    assert await talk.ask(heard.append) == []
    assert "".join(heard) == "Let me look.Here."
    roles = [message["role"] for message in provider.sent[1]["messages"]]
    assert roles == ["system", "user", "assistant", "tool", "tool"]


async def test_the_signature_beside_a_call_goes_back():
    """Gemini sends a call whole, and refuses the next request if its signature is missing."""
    signed = {"google": {"thought_signature": "CiQB4/abc"}}
    whole = {
        "id": "call_a",
        "type": "function",
        "function": {"name": "search_restaurants", "arguments": '{"query": "dosa"}'},
        "extra_content": signed,
    }
    provider = Provider(chunks({"tool_calls": [whole]}), chunks({"content": "Here."}))
    talk = talk_to(provider)
    (use,) = await talk.ask(lambda _: None)
    talk.answer([(use, "{}")])
    await talk.ask(lambda _: None)
    (sent_back,) = provider.sent[1]["messages"][2]["tool_calls"]
    assert sent_back["extra_content"] == signed


async def test_what_other_models_cost():
    talk = talk_to(Provider(chunks({"content": "Hi."})))
    await talk.ask(lambda _: None)
    assert talk.usage.cost_usd == pytest.approx((500 * 1.50 + 400 * 0.15 + 30 * 7.50) / 1_000_000)
    unknown = talk_to(Provider(chunks({"content": "Hi."})), "some-new-model")
    await unknown.ask(lambda _: None)
    assert unknown.usage.cost_usd is None, "unknown is not free"


async def test_two_whole_calls_with_the_same_index_are_two_calls():
    def whole(call_id: str, query: str) -> dict[str, Any]:
        function = {"name": "search_restaurants", "arguments": json.dumps({"query": query})}
        return {"index": 0, "id": call_id, "type": "function", "function": function}

    uses = await talk_to(Provider(chunks({"tool_calls": [whole("a", "dosa"), whole("b", "vada")]}))).ask(lambda _: None)
    assert [use.args["query"] for use in uses] == ["dosa", "vada"]


async def test_a_call_without_an_id_or_a_name_is_a_failure():
    with pytest.raises(ModelFailed):
        await talk_to(Provider(chunks({"tool_calls": [{"index": 0, "function": {"arguments": "{}"}}]}))).ask(
            lambda _: None
        )


async def test_an_answer_cut_off_in_the_middle_is_a_failure():
    cut = chunks({"content": "I found a"}).replace('"finish_reason": null', '"finish_reason": "length"')
    with pytest.raises(ModelFailed):
        await talk_to(Provider(cut)).ask(lambda _: None)


@pytest.mark.parametrize("arguments", ['{"query": "do', "[]", '"dosa"'])
async def test_arguments_that_cannot_be_read(arguments):
    call = {"index": 0, "id": "a", "type": "function", "function": {"name": "get_menu", "arguments": arguments}}
    with pytest.raises(ModelFailed):
        await talk_to(Provider(chunks({"tool_calls": [call]}))).ask(lambda _: None)


# ── Which one ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("env", "name"),
    [
        ({}, None),
        ({"anthropic_api_key": "k"}, "claude-sonnet-5-6"),
        ({"gemini_api_key": "k"}, "gemini-3.8-flash"),
        ({"anthropic_api_key": "k", "gemini_api_key": "k", "genie_model": "gemini"}, "gemini-3.8-flash"),
        ({"anthropic_api_key": "k", "genie_model": "anthropic/claude-haiku-5-5"}, "claude-haiku-5-5"),
        ({"anthropic_api_key": "k", "genie_model": "rules"}, None),
    ],
)
def test_the_model_comes_from_the_settings(env, name):
    model = pick_model(Settings(_env_file=None, **env))  # pyright: ignore[reportCallIssue]
    assert (model and model.name) == name


def test_a_model_without_its_key_is_a_mistake_and_not_a_reason_to_guess():
    with pytest.raises(ValueError, match="no API key for groq"):
        pick_model(Settings(_env_file=None, genie_model="groq/openai/gpt-oss-20b"))  # pyright: ignore[reportCallIssue]


def test_writing_to_the_cache_costs_a_quarter_more():
    assert Price(4, 20, 0.2).of(fresh=0, cached=0, written=1_000_000, output=0) == 5
