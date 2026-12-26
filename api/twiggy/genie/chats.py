"""Conversations in the database."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.db.models import Chat, ChatMessage
from twiggy.domain.errors import Refusal
from twiggy.genie.memory import Memory
from twiggy.genie.views import ChatView, MessageView, Pending, PlannerView

SHOWN = 60
"""Messages sent to the browser when it opens a chat."""


async def latest_chat(db: AsyncSession, user_id: UUID) -> Chat:
    found = await db.scalar(select(Chat).where(Chat.user_id == user_id).order_by(Chat.created_at.desc()).limit(1))
    return found or await new_chat(db, user_id)


async def new_chat(db: AsyncSession, user_id: UUID) -> Chat:
    chat = Chat(user_id=user_id, state={})
    db.add(chat)
    await db.flush()
    return chat


async def find_chat(db: AsyncSession, user_id: UUID, chat_id: UUID) -> Chat:
    chat = await db.scalar(select(Chat).where(Chat.id == chat_id, Chat.user_id == user_id))
    if chat is None:
        raise Refusal("NOT_FOUND", "There is no such conversation. Start a new one.")
    return chat


async def forget_rules(db: AsyncSession, user_id: UUID) -> None:
    """What the user should not get in this order, as they told Genie. Otherwise the next message would bring it back
    after they dropped it in the app."""
    chat = await latest_chat(db, user_id)
    chat.state = chat.state | {"diet": None, "own_diet": None, "avoid": [], "avoid_other": []}


async def messages_of(db: AsyncSession, chat_id: UUID, limit: int = SHOWN) -> list[MessageView]:
    newest = select(ChatMessage).where(ChatMessage.chat_id == chat_id).order_by(ChatMessage.id.desc()).limit(limit)
    return [message_view(message) for message in reversed(list(await db.scalars(newest)))]


async def save_message(
    db: AsyncSession, chat_id: UUID, role: str, text: str, detail: dict[str, Any] | None = None
) -> MessageView:
    message = ChatMessage(chat_id=chat_id, role=role, text=text, detail=detail or {})
    db.add(message)
    await db.flush()
    await db.refresh(message)
    return message_view(message)


def message_view(message: ChatMessage) -> MessageView:
    return MessageView.model_validate(
        {"id": message.id, "role": message.role, "text": message.text, "created_at": message.created_at}
        | message.detail
    )


def pending_of(memory: Memory) -> Pending | None:
    asked = memory.question
    if asked is None or asked.kind != "order":
        return None
    return Pending(confirmation_id=asked.confirmation_id, message_id=asked.message_id)


async def chat_view(db: AsyncSession, chat: Chat, planner: PlannerView) -> ChatView:
    return ChatView(
        chat_id=chat.id,
        messages=await messages_of(db, chat.id),
        pending=pending_of(Memory.model_validate(chat.state)),
        planner=planner,
    )
