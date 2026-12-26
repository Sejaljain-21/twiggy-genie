"""The chat with Genie. An answer is a stream of events, so words, tool calls and cards appear as they happen."""

from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import Field

from twiggy.domain.errors import Refusal
from twiggy.genie import chats
from twiggy.genie.service import Genie, Said
from twiggy.genie.views import ChatView, PastChats
from twiggy.http.common import Shopper, Twiggy, Unbuffered

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _genie(request: Request) -> Genie:
    return request.app.state.genie


TheGenie = Annotated[Genie, Depends(_genie)]


class ToGenie(Said):
    chat_id: UUID
    text: str = Field(default="", max_length=1000)


@router.get("")
async def current_chat(user: Shopper, twiggy: Twiggy, genie: TheGenie) -> ChatView:
    async with twiggy.sessions.begin() as db:
        return await chats.chat_view(db, await chats.latest_chat(db, user.id), genie.planner_view)


@router.get("/history")
async def earlier_chats(user: Shopper, twiggy: Twiggy) -> PastChats:
    async with twiggy.sessions() as db:
        return PastChats(chats=await chats.past_chats(db, user.id))


@router.get("/{chat_id}")
async def open_chat(chat_id: UUID, user: Shopper, twiggy: Twiggy, genie: TheGenie) -> ChatView:
    async with twiggy.sessions() as db:
        return await chats.chat_view(db, await chats.find_chat(db, user.id, chat_id), genie.planner_view)


@router.post("/new")
async def start_again(user: Shopper, twiggy: Twiggy, genie: TheGenie) -> ChatView:
    """Forgets what was said, not what is in the cart."""
    async with twiggy.sessions.begin() as db:
        return await chats.chat_view(db, await chats.new_chat(db, user.id), genie.planner_view)


async def _worth_answering(said: ToGenie, user: Shopper, twiggy: Twiggy) -> ToGenie:
    """Runs before the stream opens, so what is wrong with the request itself is still an ordinary error."""
    twiggy.limits.chat.hit(str(user.id))
    if not said.text.strip() and said.confirm is None:
        raise Refusal("INVALID_INPUT", "Write something first.")
    async with twiggy.sessions() as db:
        await chats.find_chat(db, user.id, said.chat_id)
    return said


@router.post("", response_class=EventSourceResponse, dependencies=[Unbuffered])
async def talk(
    said: Annotated[ToGenie, Depends(_worth_answering)], user: Shopper, genie: TheGenie
) -> AsyncIterator[ServerSentEvent]:
    async for event in genie.reply(user, said.chat_id, said):
        yield ServerSentEvent(event=event.name, data=event.data)
