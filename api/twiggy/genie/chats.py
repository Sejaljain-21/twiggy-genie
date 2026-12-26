"""Conversations in the database."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.db.models import Chat, ChatMessage
from twiggy.domain.errors import Refusal
from twiggy.genie.memory import Memory
from twiggy.genie.views import ChatView, MessageView, PastChat, Pending, PlannerView

SHOWN = 60
"""Messages sent to the browser when it opens a chat."""
LISTED = 50
"""Chats in the list of earlier ones."""


async def latest_chat(db: AsyncSession, user_id: UUID) -> Chat:
    """The one the user started or wrote in last. Going on with an earlier chat makes it the latest again."""
    said_at = (
        select(func.max(ChatMessage.created_at))
        .where(ChatMessage.chat_id == Chat.id, ChatMessage.role == "user")
        .scalar_subquery()
    )
    last_used = func.greatest(Chat.created_at, said_at)  # Postgres skips the empty one
    found = await db.scalar(select(Chat).where(Chat.user_id == user_id).order_by(last_used.desc()).limit(1))
    return found or await new_chat(db, user_id)


async def past_chats(db: AsyncSession, user_id: UUID) -> list[PastChat]:
    """The chats in which something was said, the last one used first. Each is called by its first message."""
    said = (
        select(
            ChatMessage.chat_id,
            func.min(ChatMessage.id).label("first_id"),
            func.max(ChatMessage.created_at).label("said_at"),
        )
        .join(Chat, Chat.id == ChatMessage.chat_id)
        .where(Chat.user_id == user_id, ChatMessage.role == "user")
        .group_by(ChatMessage.chat_id)
        .subquery()
    )
    rows = await db.execute(
        select(said.c.chat_id, ChatMessage.text, said.c.said_at)
        .join(ChatMessage, ChatMessage.id == said.c.first_id)
        .order_by(said.c.said_at.desc())
        .limit(LISTED)
    )
    return [PastChat(chat_id=chat_id, title=text, said_at=said_at) for chat_id, text, said_at in rows]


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
