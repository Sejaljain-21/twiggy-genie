"""Runs turns. One at a time in each chat, in the background, so closing the browser does not lose an answer."""

import asyncio
import logging
from collections import defaultdict
from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID
from weakref import WeakValueDictionary

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import DataError
from starlette.types import ASGIApp

from twiggy.db.engine import Sessions
from twiggy.db.models import Restaurant, User
from twiggy.domain.errors import CANNOT_BE_STORED, Refusal
from twiggy.domain.reading import read
from twiggy.domain.safety import allergen_label
from twiggy.domain.words import INGREDIENTS
from twiggy.genie import chats, lines
from twiggy.genie.memory import Memory
from twiggy.genie.model_planner import ModelPlanner
from twiggy.genie.models import Role, cost_or_more, pick_model
from twiggy.genie.rules import RulesPlanner
from twiggy.genie.shop import open_shop
from twiggy.genie.turn import Person, Planner, Turn
from twiggy.genie.views import Done, MessageView, PlannerView
from twiggy.settings import Settings

REMEMBERED_MESSAGES = 12
"""How much of the conversation a model reads. What matters for longer is in Memory."""

log = logging.getLogger(__name__)


class Said(BaseModel):
    """A message, or a press on "Place order", which sends the confirmation id of the card it is on."""

    text: str = ""
    confirm: str | None = None
    answer_to: int | None = None
    """The last message of ours that was on screen. A "yes" typed before a question appeared does not answer it."""


class Event(BaseModel):
    name: str
    data: dict[str, Any]


class Genie:
    def __init__(self, settings: Settings, sessions: Sessions, mcp_app: ASGIApp, now: Callable[[], datetime]) -> None:
        self._sessions, self._mcp_app, self._now = sessions, mcp_app, now
        self._model, self._daily_usd = pick_model(settings), settings.genie_daily_usd
        self._spent: dict[date, float] = {}
        self._restaurants: dict[str, tuple[str, ...]] = {}
        self._in_chat: WeakValueDictionary[UUID, asyncio.Lock] = WeakValueDictionary()
        self._running: set[asyncio.Task[None]] = set()

    async def learn_restaurant_names(self) -> None:
        """The reader needs them, or the 7 in "Dosa Junction 7" would look like a number of portions."""
        names: defaultdict[str, list[str]] = defaultdict(list)
        async with self._sessions() as db:
            for name, city in await db.execute(select(Restaurant.name, Restaurant.city)):
                names[city].append(name)
        self._restaurants = {city: tuple(found) for city, found in names.items()}

    @property
    def planner_view(self) -> PlannerView:
        if self._model is None or self._spent.get(datetime.now(UTC).date(), 0) >= self._daily_usd:
            return RulesPlanner.view
        return PlannerView(kind="model", name=self._model.name)

    async def reply(self, user: User, chat_id: UUID, said: Said) -> AsyncIterator[Event]:
        """The events of one turn. The turn itself runs on if nobody listens any more."""
        events: asyncio.Queue[Event | None] = asyncio.Queue()
        task = asyncio.create_task(self._take_turn(user, chat_id, said, events))
        self._running.add(task)
        task.add_done_callback(self._running.discard)
        while (event := await events.get()) is not None:
            yield event

    async def finish(self) -> None:
        """Lets turns that are under way end before the server stops."""
        if self._running:
            await asyncio.wait(self._running, timeout=10)

    async def _take_turn(self, user: User, chat_id: UUID, said: Said, events: asyncio.Queue[Event | None]) -> None:
        def emit(name: str, data: BaseModel) -> None:
            events.put_nowait(Event(name=name, data=data.model_dump(mode="json")))

        lock = self._in_chat.setdefault(chat_id, asyncio.Lock())
        try:
            async with lock:
                await self._answer(user, chat_id, said, emit)
        except (DataError, UnicodeEncodeError):
            emit("error", Failure(error="INVALID_INPUT", message=CANNOT_BE_STORED))
        except Refusal as refusal:  # the chat is not theirs, or the message lists more allergies than we can check
            emit("error", Failure(error=refusal.code, message=refusal.message))
        except Exception:
            log.exception("a turn failed")
            emit("error", Failure(error="INTERNAL", message=lines.FAILED.english))
        finally:
            events.put_nowait(None)

    async def _answer(self, user: User, chat_id: UUID, said: Said, emit: Callable[[str, BaseModel], None]) -> None:
        text = said.text.strip()
        async with self._sessions.begin() as db:
            chat = await chats.find_chat(db, user.id, chat_id)
            memory = Memory.model_validate(chat.state)
            history = await chats.messages_of(db, chat_id, REMEMBERED_MESSAGES)
            emit("user", await chats.save_message(db, chat_id, "user", text or "Place order"))

        restaurants = self._restaurants.get(user.city, ())
        lead_in = memory.question.lead_in if memory.question else ""
        understood = read(text, restaurants)
        if lead_in and not set(understood.dish_words) - INGREDIENTS:  # "idli khilao" is a wish and no allergy
            as_answer = read(f"{lead_in} {text}", restaurants)
            understood = understood if as_answer.unnamed_allergy else as_answer  # "not sure"
        turn = Turn(
            memory=memory,
            person=Person(
                user.diet, [allergen_label(a) for a in (*user.avoid, *user.avoid_other)], user.budget, user.city
            ),
            text=text,
            said=understood,
            emit=emit,
        )
        saw_question = said.answer_to is None or (turn.asked is not None and turn.asked.message_id == said.answer_to)
        planner, failed = self._planner(history), False
        try:
            async with open_shop(self._mcp_app, self._sessions, user.id) as shop:
                await turn.take(shop, planner, said.confirm, saw_question)
        except Exception:
            log.exception("a turn failed")
            failed = True
            memory.question = None
            turn.card = None
            turn.say(lines.FAILED_WHILE_ORDERING if turn.tried_to_order else lines.FAILED)

        async with self._sessions.begin() as db:
            chat = await chats.find_chat(db, user.id, chat_id)
            detail = {
                "tools": [t.model_dump(mode="json") for t in turn.tools],
                "card": turn.card and turn.card.model_dump(mode="json"),
            }
            message = await chats.save_message(db, chat_id, "assistant", turn.reply.strip(), detail)
            if memory.question:
                memory.question.message_id = message.id
            chat.state = memory.model_dump(mode="json")
        if turn.usage:
            today = datetime.now(UTC).date()
            self._spent = {today: self._spent.get(today, 0) + cost_or_more(turn.usage)}
        if turn.card:
            emit("card", turn.card)
        emit(
            "done",
            Done(
                message=message,
                pending=chats.pending_of(memory),
                planner=planner.view,
                usage=turn.usage,
                failed=failed,
            ),
        )

    def _planner(self, history: list[MessageView]) -> Planner:
        view = self.planner_view
        if view.kind == "rules" or self._model is None:
            return RulesPlanner()
        spoken: list[tuple[Role, str]] = [(message.role, message.text) for message in history if message.text]
        while spoken and spoken[0][0] == "assistant":  # a conversation has to start with the person
            spoken.pop(0)
        return ModelPlanner(self._model, spoken, self._now())


class Failure(BaseModel):
    error: str
    message: str
