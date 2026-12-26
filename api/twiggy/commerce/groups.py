"""Group orders: a link that lets friends put dishes in one person's cart, without an account.

A friend's dish is judged by their own diet and allergies and also by the rules of the person whose cart it is,
because that cart must never hold something its owner avoids. Friends are not told what the owner's rules are.
"""

import secrets
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.commerce.cart import OpenCart, finish, open_cart, put_line, take_out
from twiggy.commerce.catalog import dish_view, find_dish, menu_options, restaurant_view
from twiggy.commerce.views import GroupDish, GroupPage, GroupView, GuestItem, GuestName
from twiggy.db.changes import announce
from twiggy.db.models import GroupOrder, Guest
from twiggy.domain.errors import Refusal
from twiggy.domain.labels import safe_label
from twiggy.domain.safety import Eater, parse_allergens, problems
from twiggy.people import need_diet
from twiggy.settings import Settings
from twiggy.tokens import sha256

OPEN_FOR = timedelta(hours=2)
MAX_GUESTS = 20


async def start(db: AsyncSession, user_id: UUID, now: datetime) -> None:
    cart = await open_cart(db, user_id, lock=True)
    if not cart.items:
        raise Refusal("CART_EMPTY", "Add a dish first, so your friends know which restaurant it is.")
    shop = cart.items[0].option.shop
    group = await db.scalar(select(GroupOrder).where(GroupOrder.host_id == user_id))
    if group and group.restaurant_id == shop.id:
        group.expires_at = now + OPEN_FOR  # the link they already have opens again
    else:
        await db.execute(delete(GroupOrder).where(GroupOrder.host_id == user_id))
        code = secrets.token_urlsafe(9)
        db.add(GroupOrder(host_id=user_id, code=code, restaurant_id=shop.id, expires_at=now + OPEN_FOR))
    await announce(db, user_id)


async def stop(db: AsyncSession, user_id: UUID, now: datetime) -> None:
    """Closes the link. What friends already added stays in the cart."""
    await db.execute(update(GroupOrder).where(GroupOrder.host_id == user_id).values(expires_at=now))
    await announce(db, user_id)


async def group_of(db: AsyncSession, cart: OpenCart, settings: Settings, now: datetime) -> GroupView | None:
    """The host's own view of their link, for the cart panel, as long as friends can use it."""
    group = await db.scalar(select(GroupOrder).where(GroupOrder.host_id == cart.user.id))
    if group is None or _is_closed(group, cart, now):
        return None
    names = await db.scalars(select(Guest.name).where(Guest.group_id == group.id).order_by(Guest.name))
    return GroupView(
        code=group.code,
        url=f"{settings.public_url.rstrip('/')}/g/{group.code}",
        expires_at=group.expires_at,
        guests=[GuestName(name=name) for name in names],
    )


# ── What a friend can do ────────────────────────────────────────────────────


async def page(db: AsyncSession, code: str, secret: str | None, now: datetime) -> GroupPage:
    group = await _find(db, code)
    guest = await _guest(db, group, secret)
    cart = await open_cart(db, group.host_id)
    options = await menu_options(db, cart.user, group.restaurant_id)
    dishes = []
    for option in options:
        own = [p.reason for p in problems(option.dish.facts, _eater(guest))] if guest else []
        note = ", ".join(own) or ("not available in this order" if cart.objections(option) else None)
        dishes.append(GroupDish(**dish_view(option).model_dump(), can_order=note is None, note=note))
    mine = [item for item in cart.items if guest and item.line.guest_id == guest.id]
    return GroupPage(
        host_name=cart.user.name or "A friend",
        restaurant=restaurant_view(options[0].shop, options[0].km),
        closed=_is_closed(group, cart, now),
        expires_at=group.expires_at,
        me=GuestName(name=guest.name) if guest else None,
        dishes=dishes,
        my_items=[
            GuestItem(
                dish_id=item.option.dish.id,
                name=item.option.dish.name,
                quantity=item.line.quantity,
                unit_price=item.option.dish.price,
                line_total=item.cost,
            )
            for item in mine
        ],
    )


async def join(db: AsyncSession, code: str, name: str, diet: str, allergens: list[str], now: datetime) -> str:
    """Returns the secret that lets this friend, and nobody else, change their own dishes."""
    group, _ = await _open_for_a_change(db, code, now)
    guests = await db.scalar(select(func.count()).select_from(Guest).where(Guest.group_id == group.id))
    if (guests or 0) >= MAX_GUESTS:
        raise Refusal("QUANTITY_LIMIT", f"This group order already has {MAX_GUESTS} people.")
    eats, avoids = need_diet(diet), parse_allergens(allergens)
    secret = secrets.token_urlsafe(24)
    db.add(
        Guest(
            group_id=group.id,
            name=safe_label(name, "Friend", 20),  # the owner's assistant will read this name
            diet=eats.diet,
            avoid=sorted(eats.avoid | avoids.known),
            avoid_other=sorted(avoids.other),
            token_hash=sha256(secret),
        )
    )
    await announce(db, group.host_id)
    return secret


async def set_dish(db: AsyncSession, code: str, secret: str | None, dish_id: str, quantity: int, now: datetime) -> None:
    group, cart = await _open_for_a_change(db, code, now)
    guest = await _guest(db, group, secret)
    if guest is None:
        raise Refusal("UNAUTHORIZED", "Say who you are first, then add dishes.")
    option = await find_dish(db, cart.user, dish_id)
    if quantity == 0:
        mine = cart.find(option.dish.id, guest.id)
        if mine is None:
            return  # nothing to take out, so the owner's preview stays good
        await take_out(db, cart, [mine])
    else:
        if own := problems(option.dish.facts, _eater(guest)):
            code_of = "ALLERGEN_CONFLICT" if own[0].kind == "allergen" else "DIET_CONFLICT"
            raise Refusal(code_of, f"{option.dish.name} {own[0].reason}, so we did not add it for you.")
        if option.shop.id != group.restaurant_id or cart.objections(option):
            raise Refusal("FORBIDDEN", f"{option.dish.name} is not available in this order.")
        await put_line(db, cart, option, quantity, guest)
    await finish(db, group.host_id)


async def _open_for_a_change(db: AsyncSession, code: str, now: datetime) -> tuple[GroupOrder, OpenCart]:
    group = await _find(db, code)
    cart = await open_cart(db, group.host_id, lock=True)
    group = await _find(db, code)  # again: while we waited for the cart, the host may have ordered or closed it
    if _is_closed(group, cart, now):
        raise Refusal("FORBIDDEN", "This group order is closed.")
    return group, cart


async def _find(db: AsyncSession, code: str) -> GroupOrder:
    found = select(GroupOrder).where(GroupOrder.code == code).execution_options(populate_existing=True)
    group = await db.scalar(found)
    if group is None:
        raise Refusal("NOT_FOUND", "This group order is over, or the link is not complete.")
    return group


async def _guest(db: AsyncSession, group: GroupOrder, secret: str | None) -> Guest | None:
    if not secret:
        return None
    return await db.scalar(select(Guest).where(Guest.token_hash == sha256(secret), Guest.group_id == group.id))


def _is_closed(group: GroupOrder, cart: OpenCart, now: datetime) -> bool:
    """Also closed once the cart moved on to another restaurant."""
    return group.expires_at <= now or cart.row.restaurant_id not in (None, group.restaurant_id)


def _eater(guest: Guest) -> Eater:
    return Eater(guest.diet, frozenset(guest.avoid), frozenset(guest.avoid_other))  # pyright: ignore[reportArgumentType]
