"""The commerce API: restaurants, menus, the cart, orders, and the stream that keeps screens current."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.commerce import cart as carts
from twiggy.commerce import catalog, checkout, groups, orders
from twiggy.commerce.cart import NO_LIMITS, OpenCart
from twiggy.commerce.catalog import SortBy, Wants
from twiggy.commerce.views import HistoryView, LiveCart, MenuView, NearbyView, OrderView, PreviewView, SearchView
from twiggy.domain.errors import Refusal
from twiggy.domain.safety import tighten
from twiggy.domain.sizes import MAX_PER_DISH
from twiggy.genie import chats
from twiggy.http.common import Services, Shopper, SignedIn, Twiggy, Unbuffered, Wish, shopper

router = APIRouter(prefix="/api")


# ── Restaurants and menus ───────────────────────────────────────────────────


class Filters(Wish):
    query: str = Field(default="", max_length=300)
    cuisine: str | None = None
    veg_only: bool = False
    max_price: int | None = Field(default=None, ge=1)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta_minutes: int | None = Field(default=None, ge=1)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    max_spice: int | None = Field(default=None, ge=0, le=5)
    sort_by: SortBy | None = None
    limit: int = Field(default=10, ge=1, le=20)


@router.get("/restaurants")
async def find_restaurants(filters: Annotated[Filters, Query()], user: Shopper, twiggy: Twiggy) -> SearchView:
    async with twiggy.sessions() as db:
        cart = await carts.open_cart(db, user.id)
        eater = tighten(cart.eater, "veg" if filters.veg_only else None)
        return await catalog.search(db, cart.user, eater, Wants(**filters.model_dump(exclude={"veg_only"})))


@router.get("/nearby")
async def nearby(user: Shopper, twiggy: Twiggy, veg_only: bool = False) -> NearbyView:
    async with twiggy.sessions() as db:
        cart = await carts.open_cart(db, user.id)
        return await catalog.nearby(db, cart.user, tighten(cart.eater, "veg" if veg_only else None))


@router.get("/restaurants/{restaurant_id}/menu")
async def menu(restaurant_id: str, user: Shopper, twiggy: Twiggy) -> MenuView:
    async with twiggy.sessions() as db:
        cart = await carts.open_cart(db, user.id)
        return await catalog.get_menu(db, cart.user, cart.eater, restaurant_id)


# ── Cart ────────────────────────────────────────────────────────────────────


class NewItem(Wish):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=MAX_PER_DISH)
    replace_cart: bool = False
    restaurant_id: str | None = None


class NewQuantity(BaseModel):
    quantity: int = Field(ge=0, le=MAX_PER_DISH)


@router.get("/cart")
async def see_cart(user: Shopper, twiggy: Twiggy) -> LiveCart:
    async with twiggy.sessions() as db:
        return await _live_cart(db, twiggy, await carts.open_cart(db, user.id))


@router.post("/cart/items")
async def add_item(item: NewItem, user: Shopper, twiggy: Twiggy) -> LiveCart:
    async with twiggy.sessions.begin() as db:
        cart = await carts.add(
            db,
            user.id,
            item.dish_id,
            item.quantity,
            replace_cart=item.replace_cart,
            restaurant_id=item.restaurant_id,
        )
        return await _live_cart(db, twiggy, cart)


@router.patch("/cart/items/{dish_id}")
async def set_item(dish_id: str, item: NewQuantity, user: Shopper, twiggy: Twiggy) -> LiveCart:
    async with twiggy.sessions.begin() as db:
        return await _live_cart(db, twiggy, await carts.set_quantity(db, user.id, dish_id, item.quantity))


@router.delete("/cart/lines/{line_id}")
async def remove_line(line_id: int, user: Shopper, twiggy: Twiggy) -> LiveCart:
    async with twiggy.sessions.begin() as db:
        return await _live_cart(db, twiggy, await carts.remove_line(db, user.id, line_id))


@router.delete("/cart")
async def empty_cart(user: Shopper, twiggy: Twiggy) -> LiveCart:
    async with twiggy.sessions.begin() as db:
        return await _live_cart(db, twiggy, await carts.clear(db, user.id))


@router.delete("/cart/rules")
async def forget_order_rules(user: SignedIn, twiggy: Twiggy) -> LiveCart:
    """Takes a click in the app. No token gets here, so no assistant can lift "no peanuts today" and keep the food."""
    async with twiggy.sessions.begin() as db:
        await chats.forget_rules(db, user.id)
        return await _live_cart(db, twiggy, await carts.forget_rules(db, user.id))


@router.post("/cart/preview")
async def preview(user: Shopper, twiggy: Twiggy) -> PreviewView:
    async with twiggy.sessions.begin() as db:
        shown = await checkout.preview(db, user.id, NO_LIMITS, twiggy.settings, twiggy.now())
    if isinstance(shown, Refusal):
        raise shown
    return shown


async def _live_cart(db: AsyncSession, twiggy: Services, cart: OpenCart) -> LiveCart:
    group = await groups.group_of(db, cart, twiggy.settings, twiggy.now())
    return LiveCart(**dict(carts.cart_view(cart)), group=group)


# ── Orders ──────────────────────────────────────────────────────────────────


class Agreed(BaseModel):
    confirmation_id: str = Field(max_length=100)


@router.post("/orders", status_code=201)
async def place_order(agreed: Agreed, user: Shopper, twiggy: Twiggy) -> OrderView:
    async with twiggy.sessions.begin() as db:
        placed = await checkout.place(db, user.id, agreed.confirmation_id, twiggy.settings, twiggy.now())
    if isinstance(placed, Refusal):
        raise placed
    return placed


@router.get("/orders")
async def past_orders(user: Shopper, twiggy: Twiggy) -> HistoryView:
    async with twiggy.sessions() as db:
        cart = await carts.open_cart(db, user.id)
        return await orders.history(db, cart.user, cart.eater, 30, twiggy.now())


@router.get("/orders/{order_id}")
async def see_order(order_id: str, user: Shopper, twiggy: Twiggy) -> OrderView:
    async with twiggy.sessions() as db:
        return orders.order_view(await orders.find_order(db, user.id, order_id), twiggy.now())


@router.post("/orders/{order_id}/cancel")
async def cancel_order(order_id: str, user: Shopper, twiggy: Twiggy) -> OrderView:
    async with twiggy.sessions.begin() as db:
        return orders.order_view(await orders.cancel(db, user.id, order_id, twiggy.now()), twiggy.now())


# ── Live ────────────────────────────────────────────────────────────────────


class LiveState(BaseModel):
    cart: LiveCart
    orders: list[OrderView]


MOST_SCREENS = 10


def _one_more_screen(user: Shopper, twiggy: Twiggy) -> None:
    """Checked here, because once the stream has begun it is too late for a refusal."""
    if twiggy.changes.screens(user.id) >= MOST_SCREENS:
        raise Refusal("RATE_LIMITED", "Twiggy is open in too many windows. Close one.", retry_after_seconds=30)


@router.get("/live", response_class=EventSourceResponse, dependencies=[Unbuffered, Depends(_one_more_screen)])
async def live(request: Request, user: Shopper, twiggy: Twiggy) -> AsyncIterator[ServerSentEvent]:
    """The cart and the running orders, sent on connecting, after every change, and when an order reaches its next
    step. Each event carries the whole state, so a missed one does no harm."""
    with twiggy.changes.watch(user.id) as changed:
        while True:
            changed.clear()
            try:
                await shopper(request, twiggy)
            except Refusal:
                return  # logged out in another window since the last event
            state = await _live_state(user.id, twiggy)
            yield ServerSentEvent(event="state", data=state)
            next_step = min((o.next_change_at for o in state.orders if o.next_change_at), default=None)
            with suppress(TimeoutError):
                await asyncio.wait_for(changed.wait(), _seconds_until(next_step, twiggy.now()))


async def _live_state(user_id: UUID, twiggy: Services) -> LiveState:
    async with twiggy.sessions() as db:
        cart = await _live_cart(db, twiggy, await carts.open_cart(db, user_id))
        shown = await orders.orders_on_screen(db, user_id, twiggy.now())
        return LiveState(cart=cart, orders=[orders.order_view(order, twiggy.now()) for order in shown])


def _seconds_until(moment: datetime | None, now: datetime) -> float | None:
    return None if moment is None else max(0.0, (moment - now).total_seconds()) + 0.05
