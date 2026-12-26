"""What a chat looks like to the browser. The same shapes are stored with each message."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, PlainSerializer

Utc = Annotated[datetime, PlainSerializer(lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ"), when_used="json")]
Shown = dict[str, Any]
"""Part of a tool result, passed on as the shop sent it."""


class ToolTrace(BaseModel):
    id: str
    tool: str
    label: str
    status: Literal["running", "ok", "refused"] = "running"
    summary: str = ""
    args: Shown = Field(default_factory=dict)
    ms: int = 0


class PreviewCard(BaseModel):
    type: Literal["preview"] = "preview"
    preview: Shown


class OrderCard(BaseModel):
    type: Literal["order"] = "order"
    order: Shown


class ChoicesCard(BaseModel):
    type: Literal["choices"] = "choices"
    options: list[str]


class DishesCard(BaseModel):
    type: Literal["dishes"] = "dishes"
    dishes: list[Shown]


Card = Annotated[PreviewCard | OrderCard | ChoicesCard | DishesCard, Field(discriminator="type")]


class MessageView(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    text: str
    tools: list[ToolTrace] = Field(default_factory=list)
    card: Card | None = None
    created_at: Utc


class Pending(BaseModel):
    confirmation_id: str
    message_id: int


class PlannerView(BaseModel):
    kind: Literal["model", "rules"]
    name: str


class ChatView(BaseModel):
    chat_id: UUID
    messages: list[MessageView]
    pending: Pending | None
    planner: PlannerView


class PastChat(BaseModel):
    chat_id: UUID
    title: str
    said_at: Utc


class PastChats(BaseModel):
    chats: list[PastChat]


class Usage(BaseModel):
    """What a model charged for one turn. The cost is empty when we do not know the model's price."""

    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None


class Done(BaseModel):
    message: MessageView
    pending: Pending | None
    planner: PlannerView
    usage: Usage | None
    failed: bool
    """The turn broke on our side. The message says so, and says whether something may have been ordered."""
