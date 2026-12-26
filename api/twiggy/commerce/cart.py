"""The cart: one per user, dishes from one restaurant.

Every change locks the user's cart row first, so two assistants adding at the same moment take turns. A refusal is an
exception, which rolls the whole transaction back: a refused change changes nothing.
"""

from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from twiggy.commerce.catalog import Option, find_dish, option_for
from twiggy.commerce.views import CartView, LineProblem, LineView, OrderRulesView, ShopView
from twiggy.db.changes import announce
from twiggy.db.engine import Sessions
from twiggy.db.models import Cart, CartLine, Dish, Guest, User
from twiggy.domain.errors import Code, Refusal
from twiggy.domain.safety import Allergen, Diet, Eater, allergen_label, problems, tighten
from twiggy.domain.sizes import MAX_PER_DISH, MAX_PORTIONS

_MOST_IN_ONE_CART = 40
"""Things to avoid that no menu labels. Every dish name is searched for each of them."""


@dataclass(frozen=True)
class Limits:
    """What was asked for this order on top of the profile. It can only make things stricter."""

    diet: Diet | None = None
    avoid: frozenset[Allergen] = frozenset()
    avoid_other: frozenset[str] = frozenset()
    max_total: int | None = None
    max_eta_minutes: int | None = None


NO_LIMITS = Limits()


@dataclass(frozen=True)
class Item:
    line: CartLine
    option: Option
    guest: Guest | None

    @property
    def cost(self) -> int:
        return self.line.quantity * self.option.dish.price


@dataclass(frozen=True)
class OpenCart:
    """The cart as it was read in this transaction."""

    user: User
    row: Cart
    items: list[Item]
    dropped_rules: tuple[str, ...] = ()
    """What was said for this order only, and ended because this change left the cart empty."""

    @property
    def eater(self) -> Eater:
        """The profile, plus the rules said for this order only."""
        return tighten(self.user.eater, self.row.diet, _known(self.row.avoid), self.row.avoid_other)

    @property
    def total(self) -> int:
        return sum(item.cost for item in self.items)

    @property
    def portions(self) -> int:
        return sum(item.line.quantity for item in self.items)

    @property
    def eta_minutes(self) -> int | None:
        """The slowest dish decides. They all come from one restaurant, so the road is the same."""
        return max((item.option.eta for item in self.items), default=None)

    @property
    def over_budget(self) -> bool:
        return self.user.budget is not None and self.total > self.user.budget

    def find(self, dish_id: str, guest_id: UUID | None = None) -> Item | None:
        return next((i for i in self.items if i.option.dish.id == dish_id and i.line.guest_id == guest_id), None)

    def objections(self, option: Option, guest: Guest | None = None) -> list[tuple[Code, str]]:
        """Every reason this dish cannot be in this cart right now, most serious first."""
        dish, shop = option.dish, option.shop
        eater = self.eater
        if guest:
            eater = tighten(eater, guest.diet, _known(guest.avoid), guest.avoid_other)
        found: list[tuple[Code, str]] = [
            ("ALLERGEN_CONFLICT" if p.kind == "allergen" else "DIET_CONFLICT", f"{dish.name} {p.reason}.")
            for p in problems(dish.facts, eater)
        ]
        if not shop.is_open:
            found.append(("RESTAURANT_CLOSED", f"{shop.name} is closed right now."))
        if shop.city != self.user.city:
            found.append(("OUT_OF_AREA", f"{shop.name} delivers in {shop.city} only, not in {self.user.city}."))
        return found


async def open_cart(db: AsyncSession, user_id: UUID, lock: bool = False) -> OpenCart:
    """With a lock, nobody else can change this cart or this profile until the transaction ends."""
    cart = select(Cart).where(Cart.user_id == user_id).execution_options(populate_existing=True)
    row = (await db.scalars(cart.with_for_update() if lock else cart)).one()
    user = (await db.scalars(select(User).where(User.id == user_id).execution_options(populate_existing=True))).one()
    found = await db.execute(
        select(CartLine, Dish, Guest)
        .join(Dish, Dish.id == CartLine.dish_id)
        .join(Dish.restaurant)
        .outerjoin(Guest, Guest.id == CartLine.guest_id)
        .options(contains_eager(Dish.restaurant))
        .where(CartLine.user_id == user_id)
        .order_by(CartLine.id)
    )
    return OpenCart(user, row, [Item(line, option_for(dish, user), guest) for line, dish, guest in found])


# ── Changes ─────────────────────────────────────────────────────────────────


@asynccontextmanager
async def keeping_rules(sessions: Sessions, user_id: UUID, limits: Limits) -> AsyncIterator[AsyncSession]:
    """A transaction for one change. If the change is refused, only a "no peanuts" that came with it stays. Without
    that, the next call could order the peanuts that are already in the cart."""
    try:
        async with sessions.begin() as db:
            yield db
    except Refusal:
        async with sessions.begin() as db:
            cart = await open_cart(db, user_id, lock=True)
            if cart.items and remember_rules(cart, limits):
                cart.row.version += 1
                await announce(db, user_id)
        raise


async def add(
    db: AsyncSession,
    user_id: UUID,
    dish_id: str,
    quantity: int,
    limits: Limits = NO_LIMITS,
    replace_cart: bool = False,
    restaurant_id: str | None = None,
) -> OpenCart:
    """Adds portions of a dish, on top of any already there."""
    cart = await open_cart(db, user_id, lock=True)
    remember_rules(cart, limits)
    option = await find_dish(db, cart.user, dish_id)
    if restaurant_id and restaurant_id.strip().upper() != option.shop.id:
        raise Refusal(
            "INVALID_INPUT",
            f"{option.dish.name} ({option.dish.id}) is sold by {option.shop.name} ({option.shop.id}), not by "
            f"{restaurant_id[:20]}. The cart was not changed.",
        )
    if replace_cart and cart.row.restaurant_id != option.shop.id:
        cart = await take_out(db, cart, cart.items)
    already = cart.find(option.dish.id)
    await put_line(db, cart, option, quantity + (already.line.quantity if already else 0))
    return await finish(db, user_id, limits)


async def set_quantity(
    db: AsyncSession, user_id: UUID, dish_id: str, quantity: int, limits: Limits = NO_LIMITS
) -> OpenCart:
    """Makes it exactly this many. 0 takes the dish out."""
    cart = await open_cart(db, user_id, lock=True)
    remember_rules(cart, limits)
    items = _lines_of(cart, dish_id)
    if quantity == 0:
        await take_out(db, cart, items)
        return await finish(db, user_id)  # taking food out is never refused
    line = _the_only(items)
    await put_line(db, cart, line.option, quantity, line.guest)
    return await finish(db, user_id, limits)


async def remove_line(db: AsyncSession, user_id: UUID, line_id: int) -> OpenCart:
    """Takes out one line. Two friends can have the same dish, and then its id is not enough."""
    cart = await open_cart(db, user_id, lock=True)
    await take_out(db, cart, [item for item in cart.items if item.line.id == line_id])
    return await finish(db, user_id)


async def swap(
    db: AsyncSession, user_id: UUID, dish_id: str, new_dish_id: str, quantity: int | None, limits: Limits
) -> OpenCart:
    """Trades one dish for another in one step, so a refused swap leaves the old dish where it was."""
    cart = await open_cart(db, user_id, lock=True)
    remember_rules(cart, limits)
    old = _the_only(_lines_of(cart, dish_id))
    option = await find_dish(db, cart.user, new_dish_id)
    cart = await take_out(db, cart, [old])
    already = cart.find(option.dish.id, old.line.guest_id)
    wanted = old.line.quantity if quantity is None else quantity
    # The new dish is for the same person, so a friend's dish is still judged by that friend's allergies.
    await put_line(db, cart, option, wanted + (already.line.quantity if already else 0), old.guest)
    return await finish(db, user_id, limits)


async def clear(db: AsyncSession, user_id: UUID) -> OpenCart:
    cart = await open_cart(db, user_id, lock=True)
    await take_out(db, cart, cart.items)
    return await finish(db, user_id)


async def forget_rules(db: AsyncSession, user_id: UUID) -> OpenCart:
    """Drops "no peanuts today" and keeps the food. Only a click in the web app gets here."""
    cart = await open_cart(db, user_id, lock=True)
    cart.row.diet, cart.row.avoid, cart.row.avoid_other = None, [], []
    return await finish(db, user_id)


_ELSEWHERE = "Choose a dish from another restaurant. search_restaurants lists only open ones in the user's city."
_ANOTHER_DISH = (
    "Choose another dish. No tool changes the user's profile. A rule said for this order stays until the cart is "
    "ordered or empty."
)


async def put_line(db: AsyncSession, cart: OpenCart, option: Option, quantity: int, guest: Guest | None = None) -> None:
    """Writes one line of the cart. Nothing else does, so nothing gets into a cart without these checks."""
    dish, shop = option.dish, option.shop
    if objections := cart.objections(option, guest):
        raise Refusal(
            objections[0][0],
            " ".join(sentence for _, sentence in objections) + " The cart was not changed.",
            _ELSEWHERE if {"RESTAURANT_CLOSED", "OUT_OF_AREA"} & {code for code, _ in objections} else _ANOTHER_DISH,
            dish_id=dish.id,
        )
    if cart.items and cart.row.restaurant_id != shop.id:
        current = cart.items[0].option.shop.name
        raise Refusal(
            "OTHER_RESTAURANT_IN_CART",
            f"The cart holds food from {current}, and one order comes from one restaurant. The cart was not changed.",
            f"Ask the user whether to start again with {shop.name}. If they agree, call "
            f"add_to_cart for {option.dish.id} with replace_cart true.",
            cart_restaurant=current,
        )
    line = cart.find(dish.id, guest.id if guest else None)
    portions = cart.portions - (line.line.quantity if line else 0) + quantity
    if quantity > MAX_PER_DISH or portions > MAX_PORTIONS:
        raise Refusal(
            "QUANTITY_LIMIT",
            f"An order takes up to {MAX_PER_DISH} of one dish and {MAX_PORTIONS} portions in all. "
            "The cart was not changed.",
        )
    if line:
        line.line.quantity = quantity
    else:
        guest_id = guest.id if guest else None
        db.add(CartLine(user_id=cart.user.id, dish_id=dish.id, quantity=quantity, guest_id=guest_id))
    cart.row.restaurant_id = shop.id


def remember_rules(cart: OpenCart, limits: Limits) -> bool:
    """Keeps what was said about food for this order with the cart. Returns whether that made it stricter."""
    before = cart.eater
    after = tighten(before, limits.diet, limits.avoid, limits.avoid_other)
    if after == before:
        return False
    if len(after.avoid_other) > _MOST_IN_ONE_CART:
        raise Refusal("INVALID_INPUT", f"That makes more than {_MOST_IN_ONE_CART} things that no menu labels.")
    if after.diet != before.diet:
        cart.row.diet = after.diet
    cart.row.avoid = sorted(after.avoid - cart.user.eater.avoid)
    cart.row.avoid_other = sorted(after.avoid_other - cart.user.eater.avoid_other)
    return True


def check_limits(cart: OpenCart, limits: Limits) -> None:
    if limits.max_total is not None and cart.total > limits.max_total:
        raise Refusal(
            "OVER_LIMIT",
            f"That comes to ₹{cart.total:,}, above the limit of ₹{limits.max_total:,}. The cart was not changed.",
            total=cart.total,
            max_total=limits.max_total,
        )
    eta = cart.eta_minutes
    if limits.max_eta_minutes is not None and eta is not None and eta > limits.max_eta_minutes:
        raise Refusal(
            "OVER_LIMIT",
            f"That takes {eta} minutes, longer than the limit of {limits.max_eta_minutes}. The cart was not changed.",
            eta_minutes=eta,
            max_eta_minutes=limits.max_eta_minutes,
        )


def _lines_of(cart: OpenCart, dish_id: str) -> list[Item]:
    """The owner's own line of a dish. Without one, the lines friends added to a group order."""
    wanted = dish_id.strip().upper()
    lines = [item for item in cart.items if item.option.dish.id == wanted]
    if not lines:
        raise Refusal("NOT_IN_CART", f"{wanted[:20]} is not in the cart.", "Call view_cart to see what is.")
    return [item for item in lines if item.guest is None] or lines


def _the_only(lines: list[Item]) -> Item:
    """Several friends can have the same dish. Changing one person's food must not be a guess."""
    if len(lines) > 1:
        names = " and ".join(line.guest.name for line in lines if line.guest)
        raise Refusal(
            "INVALID_INPUT",
            f"{names} each added {lines[0].option.dish.name}. The cart was not changed.",
            "Ask them to change it through their link, or take it out for all of them with quantity 0.",
        )
    return lines[0]


async def take_out(db: AsyncSession, cart: OpenCart, items: Iterable[Item]) -> OpenCart:
    gone = {item.line.id for item in items}
    for item in cart.items:
        if item.line.id in gone:
            await db.delete(item.line)
    await db.flush()
    return OpenCart(cart.user, cart.row, [item for item in cart.items if item.line.id not in gone])


async def finish(db: AsyncSession, user_id: UUID, limits: Limits = NO_LIMITS) -> OpenCart:
    """What every change ends with: read it back, check the limits, give it a new version, tell open screens."""
    await db.flush()
    cart = await open_cart(db, user_id)
    check_limits(cart, limits)
    cart.row.version += 1
    if not cart.items:
        cart = replace(cart, dropped_rules=_rules_of(cart.row))
        cart.row.restaurant_id = None
        cart.row.diet, cart.row.avoid, cart.row.avoid_other = None, [], []
    await announce(db, user_id)
    return cart


def _rules_of(row: Cart) -> tuple[str, ...]:
    diet = (f"{row.diet} only",) if row.diet else ()
    return (*diet, *(f"no {allergen_label(thing)}" for thing in (*row.avoid, *row.avoid_other)))


# ── Showing it ──────────────────────────────────────────────────────────────


def cart_view(cart: OpenCart) -> CartView:
    shop = cart.items[0].option.shop if cart.items else None
    return CartView(
        restaurant=shop and ShopView(restaurant_id=shop.id, name=shop.name, cuisine=shop.cuisine, is_open=shop.is_open),
        items=[line_view(item) for item in cart.items],
        item_count=cart.portions,
        total=cart.total,
        eta_minutes=cart.eta_minutes,
        budget=cart.user.budget,
        over_budget=cart.over_budget,
        order_rules=OrderRulesView(
            diet=cart.row.diet, avoid=[allergen_label(a) for a in (*cart.row.avoid, *cart.row.avoid_other)]
        ),
        problems=[
            LineProblem(dish_id=item.option.dish.id, name=item.option.dish.name, reason=reason)
            for item in cart.items
            for _, reason in cart.objections(item.option, item.guest)
        ],
    )


def line_view(item: Item) -> LineView:
    dish = item.option.dish
    return LineView(
        line_id=item.line.id,
        dish_id=dish.id,
        name=dish.name,
        quantity=item.line.quantity,
        unit_price=dish.price,
        line_total=item.cost,
        veg_type=dish.veg_type,  # pyright: ignore[reportArgumentType]  (the column only holds these three)
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        added_by=item.guest.name if item.guest else None,
    )


def _known(stored: Iterable[str]) -> frozenset[Allergen]:
    return frozenset(stored)  # pyright: ignore[reportReturnType]  (only parse_allergens() writes these columns)
