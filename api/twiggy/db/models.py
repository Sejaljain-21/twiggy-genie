"""The tables. Money is whole rupees, times are UTC."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    ARRAY,
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from twiggy.domain.safety import DIETS, Allergen, Diet, DishFacts, Eater


class Base(DeclarativeBase):
    type_annotation_map = {
        str: Text,
        datetime: DateTime(timezone=True),
        list[str]: ARRAY(Text),
        dict[str, Any]: JSONB,
    }


def one_of(name: str, *values: str) -> Enum:
    """A text column that only accepts these values."""
    return Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def created() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


def owner() -> Mapped[UUID]:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


# ── People ──────────────────────────────────────────────────────────────────


class User(Base):
    """A person and what they eat. "sandbox" users come from POST /api/eval/token and "demo" users from one click;
    neither has a password, and both are deleted after two weeks."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("kind <> 'person' or (email is not null and password_hash is not null)", name="person_login"),
        CheckConstraint("budget > 0", name="budget_positive"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(one_of("user_kind", "person", "demo", "sandbox"))
    name: Mapped[str]
    email: Mapped[str | None] = mapped_column(unique=True)
    password_hash: Mapped[str | None]

    diet: Mapped[Diet] = mapped_column(one_of("diet", *DIETS))
    avoid: Mapped[list[str]] = mapped_column(default=list)
    avoid_other: Mapped[list[str]] = mapped_column(default=list)
    """Things the menus do not label, such as sesame."""
    budget: Mapped[int | None]
    city: Mapped[str]
    area: Mapped[str]
    address: Mapped[str] = mapped_column(default="")
    lat: Mapped[float]
    lng: Mapped[float]
    created_at: Mapped[datetime] = created()

    @property
    def eater(self) -> Eater:
        return Eater(self.diet, _allergens(self.avoid), frozenset(self.avoid_other))

    @property
    def deliver_to(self) -> str:
        return ", ".join(part for part in (self.address, self.area, self.city) if part)


class AccessToken(Base):
    """Every credential we hand out. Only the SHA-256 of a token is stored, and revoking one deletes its row."""

    __tablename__ = "access_tokens"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = owner()
    kind: Mapped[str] = mapped_column(one_of("token_kind", "session", "mcp", "eval", "genie", "oauth", "oauth_refresh"))
    token_hash: Mapped[str] = mapped_column(unique=True)
    label: Mapped[str] = mapped_column(default="")
    client_id: Mapped[str | None] = mapped_column(ForeignKey("oauth_clients.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = created()
    last_used_at: Mapped[datetime | None]
    expires_at: Mapped[datetime]


class OAuthClient(Base):
    """An assistant that registered itself, such as Claude."""

    __tablename__ = "oauth_clients"

    id: Mapped[str] = mapped_column(primary_key=True)
    info: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = created()


class OAuthRequest(Base):
    """One "may this assistant order for you?" question. Once allowed, it holds the hash of a one-time code."""

    __tablename__ = "oauth_requests"

    id: Mapped[str] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("oauth_clients.id", ondelete="CASCADE"))
    params: Mapped[dict[str, Any]]
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    code_hash: Mapped[str | None] = mapped_column(unique=True)
    expires_at: Mapped[datetime]


# ── Menus ───────────────────────────────────────────────────────────────────


class Restaurant(Base):
    """There is no description column on purpose: see domain/labels.py."""

    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    cuisine: Mapped[str]
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]
    is_open: Mapped[bool]
    price_band: Mapped[int] = mapped_column(SmallInteger)


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("spice_level between 0 and 5", name="spice_range"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    veg_type: Mapped[str] = mapped_column(one_of("veg_type", "veg", "egg", "nonveg"))
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int] = mapped_column(SmallInteger)
    allergens: Mapped[list[str]]
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]
    restaurant: Mapped[Restaurant] = relationship(lazy="raise")

    @property
    def facts(self) -> DishFacts:
        return DishFacts(self.name, self.veg_type, self.jain_friendly, self.allergens)


# ── Cart ────────────────────────────────────────────────────────────────────


class Cart(Base):
    """One per user, holding dishes from one restaurant. Created with the user, so there is always a row to lock."""

    __tablename__ = "carts"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    version: Mapped[int] = mapped_column(default=1)
    """Goes up when the cart or the profile changes. A confirmation id works only for the version it was issued for."""

    diet: Mapped[Diet | None] = mapped_column(one_of("order_diet", *DIETS))
    avoid: Mapped[list[str]] = mapped_column(default=list)
    avoid_other: Mapped[list[str]] = mapped_column(default=list)
    """Rules said for this order only ("no peanuts today"). They tighten the profile and go with the cart."""


class CartLine(Base):
    __tablename__ = "cart_lines"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "dish_id", "guest_id", name="one_line_per_dish", postgresql_nulls_not_distinct=True
        ),
        CheckConstraint("quantity between 1 and 50", name="quantity_range"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("carts.user_id", ondelete="CASCADE"))
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    guest_id: Mapped[UUID | None] = mapped_column(ForeignKey("guests.id", ondelete="CASCADE"))
    """The friend who added it through a group link. Empty means the cart's owner."""
    quantity: Mapped[int]


class GroupOrder(Base):
    """A link that lets friends add to one person's cart for two hours."""

    __tablename__ = "group_orders"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    host_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    code: Mapped[str] = mapped_column(unique=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    expires_at: Mapped[datetime]


class Guest(Base):
    __tablename__ = "guests"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    group_id: Mapped[UUID] = mapped_column(ForeignKey("group_orders.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    diet: Mapped[Diet] = mapped_column(one_of("guest_diet", *DIETS))
    avoid: Mapped[list[str]]
    avoid_other: Mapped[list[str]]
    token_hash: Mapped[str] = mapped_column(unique=True)


# ── Checkout and orders ─────────────────────────────────────────────────────


class Confirmation(Base):
    """Proof that this user's cart was checked and shown at exactly this price. Works once."""

    __tablename__ = "confirmations"
    __table_args__ = (Index("confirmations_user_state", "user_id", "state"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    cart_version: Mapped[int]
    total: Mapped[int]
    preview: Mapped[dict[str, Any]]
    """What was shown. The order is written from this, so it is exactly what was agreed."""
    state: Mapped[str] = mapped_column(one_of("confirmation_state", "open", "first_yes", "used"), default="open")
    """first_yes: agreed once, but it is a large order, so it takes a second preview and a second yes."""
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime]


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (Index("orders_user_placed", "user_id", "placed_at"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id", ondelete="CASCADE"), unique=True)
    """Unique, so one confirmation can never become two orders, even in a race."""
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    total: Mapped[int]
    deliver_to: Mapped[str]
    eta_minutes: Mapped[int]
    sim_speed: Mapped[float]

    # The journey, planned when the order is placed. The status is worked out from it: see domain/lifecycle.py.
    placed_at: Mapped[datetime]
    accepted_at: Mapped[datetime]
    preparing_at: Mapped[datetime]
    out_for_delivery_at: Mapped[datetime]
    delivered_at: Mapped[datetime]
    cancelled_at: Mapped[datetime | None]

    lines: Mapped[list["OrderLine"]] = relationship(lazy="selectin", order_by="OrderLine.id")
    restaurant: Mapped[Restaurant] = relationship(lazy="joined")


class OrderLine(Base):
    __tablename__ = "order_lines"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    name: Mapped[str]
    unit_price: Mapped[int]
    quantity: Mapped[int]
    added_by: Mapped[str | None]


# ── Conversations and audit ─────────────────────────────────────────────────


class Chat(Base):
    __tablename__ = "chats"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = owner()
    state: Mapped[dict[str, Any]] = mapped_column(default=dict)
    """What Genie remembers between turns: limits, rules and the question on screen."""
    created_at: Mapped[datetime] = created()


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    chat_id: Mapped[UUID] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(one_of("chat_role", "user", "assistant"))
    text: Mapped[str]
    detail: Mapped[dict[str, Any]] = mapped_column(default=dict)
    """The tool calls and the card shown with the message."""
    created_at: Mapped[datetime] = created()


class ToolCall(Base):
    """One row per MCP tool call, so people can see what an assistant did, or tried to do, for them."""

    __tablename__ = "tool_calls"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[UUID] = owner()
    client: Mapped[str]
    tool: Mapped[str]
    error: Mapped[str | None]
    summary: Mapped[str]
    ms: Mapped[int]
    at: Mapped[datetime] = created()


def _allergens(stored: list[str]) -> frozenset[Allergen]:
    return frozenset(stored)  # pyright: ignore[reportReturnType]  (only parse_allergens() writes this column)
