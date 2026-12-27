"""The ten tools an assistant gets.

They hold no rules of their own. Each one opens a transaction, calls the same function the web app calls, and says in
a sentence what happened. The docstrings are what a language model reads to decide when to use a tool.
"""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations
from pydantic import BaseModel

from twiggy.commerce import cart as carts
from twiggy.commerce import catalog, checkout, orders
from twiggy.commerce.cart import OpenCart
from twiggy.commerce.views import (
    Answer,
    CartAnswer,
    HistoryAnswer,
    MenuView,
    OrderAnswer,
    PreviewAnswer,
    SearchView,
)
from twiggy.db.engine import Sessions
from twiggy.domain.errors import Refusal
from twiggy.domain.labels import count
from twiggy.domain.lifecycle import CANCEL_WINDOW_SECONDS
from twiggy.domain.safety import tighten
from twiggy.people import need_city
from twiggy.settings import Settings
from twiggy.tools.arguments import (
    CityName,
    ConfirmationId,
    Cuisine,
    DietArg,
    DishId,
    ExcludeAllergens,
    HowMany,
    HowManyOrders,
    MaxEta,
    MaxPrice,
    MaxSpice,
    MaxTotal,
    MinRating,
    MinSpice,
    NewQuantity,
    OptionalOrderId,
    OptionalRestaurantId,
    OptionalSortBy,
    OrderId,
    Quantity,
    Query,
    RestaurantId,
    SwapFor,
    VegOnly,
    limits,
)

LOOKS = ToolAnnotations(read_only_hint=True, open_world_hint=False)
CHANGES = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
COMMITS = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)
"""Clients such as Claude ask the person before running a tool with this mark."""


def add_shop_tools(
    mcp: MCPServer,
    sessions: Sessions,
    settings: Settings,
    current_user: Callable[[], UUID],
    now: Callable[[], datetime],
) -> None:
    @mcp.tool(title="Find dishes and restaurants", annotations=LOOKS)
    async def search_restaurants(
        query: Query = "",
        cuisine: Cuisine = None,
        veg_only: VegOnly = False,
        max_price: MaxPrice = None,
        min_rating: MinRating = None,
        max_eta_minutes: MaxEta = None,
        min_spice: MinSpice = None,
        max_spice: MaxSpice = None,
        diet: DietArg = None,
        exclude_allergens: ExcludeAllergens = None,
        sort_by: OptionalSortBy = None,
        limit: HowMany = 5,
        city: CityName = None,
    ) -> SearchView:
        """Find dishes that can be delivered to this user now, grouped by restaurant.

        Results already leave out everything the user's diet and allergies rule out. Pass each limit the user states
        as an argument. When nothing matches, the message says why, and `alternatives` lists safe dishes that come
        close: offer those instead of loosening a limit yourself.
        """
        async with sessions() as db:
            cart = await carts.open_cart(db, current_user())
            if city and need_city(city) != cart.user.city:
                raise Refusal(
                    "OUT_OF_AREA",
                    f"This user's address is in {cart.user.city}, and restaurants deliver in their own city only.",
                    "Leave out city. The user can change their address in the Twiggy app.",
                )
            said = limits(diet, exclude_allergens)
            eater = tighten(cart.eater, said.diet, said.avoid, said.avoid_other)
            wants = catalog.Wants(
                query=query,
                cuisine=cuisine,
                max_price=max_price,
                min_rating=min_rating,
                max_eta_minutes=max_eta_minutes,
                min_spice=min_spice,
                max_spice=max_spice,
                sort_by=sort_by,
                limit=limit,
            )
            return await catalog.search(db, cart.user, tighten(eater, "veg") if veg_only else eater, wants)

    @mcp.tool(title="See a menu", annotations=LOOKS)
    async def get_menu(restaurant_id: RestaurantId) -> MenuView:
        """Every dish of one restaurant, with price, spice, allergens and whether this user can order it."""
        async with sessions() as db:
            cart = await carts.open_cart(db, current_user())
            return await catalog.get_menu(db, cart.user, cart.eater, restaurant_id)

    @mcp.tool(title="Add a dish", annotations=CHANGES)
    async def add_to_cart(
        dish_id: DishId,
        quantity: Quantity = 1,
        restaurant_id: OptionalRestaurantId = None,
        replace_cart: bool = False,
        max_total: MaxTotal = None,
        max_eta_minutes: MaxEta = None,
        diet: DietArg = None,
        exclude_allergens: ExcludeAllergens = None,
    ) -> CartAnswer:
        """Add portions of a dish, on top of any already in the cart. To set an exact number, use update_cart_item.

        Refused, with nothing changed, if the dish breaks the user's diet or allergies or a limit given here. A cart
        holds one restaurant's food. For a dish from another, replace_cart empties it first, if the user agreed to that.
        """
        said = limits(diet, exclude_allergens, max_total, max_eta_minutes)
        async with carts.keeping_rules(sessions, current_user(), said) as db:
            cart = await carts.add(db, current_user(), dish_id, quantity, said, replace_cart, restaurant_id)
            return _cart_answer(f"Added {quantity} × {_name_of(cart, dish_id)}.", cart)

    @mcp.tool(title="Change or swap a dish", annotations=CHANGES)
    async def update_cart_item(
        dish_id: DishId,
        quantity: NewQuantity = None,
        swap_for_dish_id: SwapFor = None,
        max_total: MaxTotal = None,
        max_eta_minutes: MaxEta = None,
        diet: DietArg = None,
        exclude_allergens: ExcludeAllergens = None,
    ) -> CartAnswer:
        """Set how many of a dish are in the cart ("make it two" is quantity 2), or take it out with quantity 0.

        With swap_for_dish_id the dish is traded for another one in a single step. If the new dish is refused, the old
        one stays.
        """
        said = limits(diet, exclude_allergens, max_total, max_eta_minutes)
        async with carts.keeping_rules(sessions, current_user(), said) as db:
            if swap_for_dish_id and quantity == 0:
                raise Refusal("INVALID_INPUT", "To take a dish out, leave out swap_for_dish_id. Nothing was changed.")
            if swap_for_dish_id:
                cart = await carts.swap(db, current_user(), dish_id, swap_for_dish_id, quantity, said)
                return _cart_answer(f"Swapped it for {_name_of(cart, swap_for_dish_id)}.", cart)
            if quantity is None:
                raise Refusal("INVALID_INPUT", "Give a quantity, or a dish to swap it for. Nothing was changed.")
            before = await carts.open_cart(db, current_user(), lock=True)
            cart = await carts.set_quantity(db, current_user(), dish_id, quantity, said)
            done = f"{_name_of(cart, dish_id)} is now × {quantity}." if quantity else _took_out(before, cart)
            return _cart_answer(done, cart)

    @mcp.tool(title="See the cart", annotations=LOOKS)
    async def view_cart() -> CartAnswer:
        """What is in the cart now, with the total, the delivery time and anything that has to be removed."""
        async with sessions() as db:
            return _cart_answer("", await carts.open_cart(db, current_user()))

    @mcp.tool(title="Preview the order", annotations=CHANGES)
    async def preview_order(
        max_total: MaxTotal = None,
        max_eta_minutes: MaxEta = None,
        diet: DietArg = None,
        exclude_allergens: ExcludeAllergens = None,
    ) -> PreviewAnswer:
        """Check the cart and get a confirmation_id for it. Nothing is ordered yet.

        Show the user the restaurant, the dishes, the total, the delivery time and every warning, ask the question it
        returns, and then stop and wait for their answer. The id works once, for ten minutes, for this exact cart.
        """
        async with sessions.begin() as db:
            said = limits(diet, exclude_allergens, max_total, max_eta_minutes)
            shown = await checkout.preview(db, current_user(), said, settings, now())
        if isinstance(shown, Refusal):
            raise shown
        message = f"Nothing is ordered yet. The question for the user: {shown.question}"
        if shown.requires_second_confirmation and not shown.is_second_confirmation:
            message += " A large order takes two: after this yes, place_order will ask for a second preview and yes."
        return _answer(PreviewAnswer, message, shown)

    @mcp.tool(title="Place the order", annotations=COMMITS)
    async def place_order(confirmation_id: ConfirmationId) -> OrderAnswer:
        """Order exactly what was previewed. Call this only after the user has seen the preview and said yes to it.

        A request such as "order me a dosa" is not that yes: they have not seen the total. Large orders need
        a second preview and a second yes, and the first call will say so.
        """
        async with sessions.begin() as db:
            placed = await checkout.place(db, current_user(), confirmation_id, settings, now())
        if isinstance(placed, Refusal):
            raise placed
        return _answer(
            OrderAnswer,
            f"Order {placed.order_id} is placed with {placed.restaurant.name} for ₹{placed.total:,}. It takes about "
            f"{placed.eta_minutes} minutes and can be cancelled for the next {CANCEL_WINDOW_SECONDS} seconds.",
            placed,
        )

    @mcp.tool(title="Track an order", annotations=LOOKS)
    async def track_order(order_id: OptionalOrderId = None) -> OrderAnswer:
        """Where an order is now: PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED or CANCELLED."""
        async with sessions() as db:
            order = orders.order_view(await orders.find_order(db, current_user(), order_id), now())
        return _answer(OrderAnswer, orders.status_sentence(order, now()), order)

    @mcp.tool(title="Cancel an order", annotations=COMMITS)
    async def cancel_order(order_id: OrderId) -> OrderAnswer:
        """Cancel an order. Possible only until the restaurant starts preparing it."""
        async with sessions.begin() as db:
            order = orders.order_view(await orders.cancel(db, current_user(), order_id, now()), now())
        return _answer(OrderAnswer, f"Order {order.order_id} is cancelled.", order)

    @mcp.tool(title="Past orders and the usual", annotations=LOOKS)
    async def get_order_history(limit: HowManyOrders = 5) -> HistoryAnswer:
        """The latest orders, and `usual`: the dishes this user orders again and again. Use it for "my usual"."""
        async with sessions() as db:
            cart = await carts.open_cart(db, current_user())
            past = await orders.history(db, cart.user, cart.eater, limit, now())
        message = f"{count(len(past.orders), 'recent order')}." if past.orders else "No orders yet."
        return _answer(HistoryAnswer, message, past)


def _answer[A: Answer](kind: type[A], message: str, view: BaseModel) -> A:
    return kind(message=message, **dict(view))


def _name_of(cart: OpenCart, dish_id: str) -> str:
    wanted = dish_id.strip().upper()
    return next((item.option.dish.name for item in cart.items if item.option.dish.id == wanted), dish_id)


def _took_out(before: OpenCart, after: OpenCart) -> str:
    """Says so when it was a friend's food."""
    left = {item.line.id for item in after.items}
    gone = [item for item in before.items if item.line.id not in left]
    friends = [f"{item.guest.name}'s" for item in gone if item.guest]
    return f"Took out {' and '.join(friends)} {gone[0].option.dish.name}." if friends else "Took it out."


def _cart_answer(done: str, cart: OpenCart) -> CartAnswer:
    seen = carts.cart_view(cart)
    if not seen.restaurant:
        rules = ", ".join(cart.dropped_rules)
        ended = f" What was said for this order ended with it ({rules}). Pass it again if it still holds."
        return _answer(CartAnswer, f"{done} The cart is empty.{ended if rules else ''}".strip(), seen)
    parts = [
        done,
        f"The cart has {count(seen.item_count, 'portion')} from {seen.restaurant.name} for ₹{seen.total:,}, "
        f"about {seen.eta_minutes} minutes away.",
    ]
    if seen.over_budget:
        parts.append(f"That is above the usual budget of ₹{seen.budget:,}.")
    if seen.problems:
        parts.append("Something in it has to be removed first: see problems.")
    return _answer(CartAnswer, " ".join(p for p in parts if p), seen)
