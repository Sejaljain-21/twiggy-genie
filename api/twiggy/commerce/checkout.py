"""The only way to an order: preview, a yes from the user, place.

The rule "nobody is charged for something they did not see" lives here and not in a prompt. place() needs an id that
only preview() can create, and that id stands for one user, one version of the cart and one total, for ten minutes,
once. A model can forget an instruction or be talked out of it. It cannot guess 96 random bits.

What the id proves is that this exact order was previewed for this user. That a person then said yes is up to the
client. Genie checks it in code (genie/turn.py); other assistants are told to ask, and show their own prompt because
place_order is marked as a tool with consequences.
"""

import secrets
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.commerce.cart import Limits, OpenCart, cart_view, check_limits, clear, open_cart, remember_rules
from twiggy.commerce.orders import order_view
from twiggy.commerce.views import OrderView, PreviewView
from twiggy.db.models import Confirmation, GroupOrder, Order, OrderLine
from twiggy.domain.errors import Refusal
from twiggy.domain.eta import slowest_prep
from twiggy.domain.lifecycle import plan_journey
from twiggy.domain.sizes import SECOND_YES_ABOVE
from twiggy.settings import Settings

_PREVIEW_AGAIN = "Call preview_order again, show the user the new preview and ask for a yes."


async def preview(
    db: AsyncSession, user_id: UUID, limits: Limits, settings: Settings, now: datetime
) -> PreviewView | Refusal:
    """Shows what would be ordered, and gives it an id.

    A yes is about what was shown last, so older ids stop working here. A first yes to a large order counts for this
    preview and for no later one: after "yes" and "no", it takes two new ones.

    A refusal is returned, not raised. Raising would roll back the "no peanuts" that came with this call, and the next
    preview would let the peanuts through.
    """
    cart = await open_cart(db, user_id, lock=True)
    if cart.items and remember_rules(cart, limits):
        cart.row.version += 1
    older = await db.execute(
        update(Confirmation)
        .where(Confirmation.user_id == user_id, Confirmation.state != "used", Confirmation.expires_at > now)
        .values(expires_at=now)
        .returning(Confirmation.state, Confirmation.cart_version)
    )
    said_yes_once = ("first_yes", cart.row.version) in [(state, version) for state, version in older]
    try:
        _refuse_unless_orderable(cart)
        check_limits(cart, limits)
    except Refusal as refusal:
        return refusal

    shown = _preview_view(cart, said_yes_once, now + timedelta(seconds=settings.confirmation_seconds))
    db.add(
        Confirmation(
            id=shown.confirmation_id,
            user_id=user_id,
            cart_version=cart.row.version,
            total=shown.total,
            preview=shown.model_dump(mode="json"),
            created_at=now,
            expires_at=shown.expires_at,
        )
    )
    return shown


async def place(
    db: AsyncSession, user_id: UUID, confirmation_id: str, settings: Settings, now: datetime
) -> OrderView | Refusal:
    """Places the order that was previewed.

    One refusal is returned instead of raised: raising would roll back the note that the user agreed once.
    """
    # Two calls with the same id cannot both get past here: the second waits, and then finds the id used.
    cart = await open_cart(db, user_id, lock=True)
    agreed = await db.scalar(
        select(Confirmation).where(Confirmation.id == confirmation_id.strip(), Confirmation.user_id == user_id)
    )
    if agreed is None:
        raise Refusal(
            "CONFIRMATION_INVALID",
            "That is not a confirmation id for this user. Nothing was ordered.",
            "Call preview_order, show the user what it returns, and use its confirmation_id after they say yes.",
        )
    if agreed.state == "used":
        order_id = await db.scalar(select(Order.id).where(Order.confirmation_id == agreed.id))
        raise Refusal(
            "CONFIRMATION_USED",
            f"This was already placed as order {order_id}. It was not ordered again.",
            existing_order_id=order_id,
        )
    if agreed.cart_version != cart.row.version:
        raise Refusal(
            "CART_CHANGED", "The cart or the profile changed after that preview. Nothing was ordered.", _PREVIEW_AGAIN
        )
    if agreed.expires_at <= now:
        raise Refusal("CONFIRMATION_EXPIRED", "That preview is no longer valid. Nothing was ordered.", _PREVIEW_AGAIN)
    _refuse_unless_orderable(cart)
    if cart.total != agreed.total:
        raise Refusal("CART_CHANGED", "Prices changed after that preview. Nothing was ordered.", _PREVIEW_AGAIN)

    shown = PreviewView.model_validate(agreed.preview)
    if shown.requires_second_confirmation and not shown.is_second_confirmation:
        agreed.state = "first_yes"
        agreed.expires_at = now + timedelta(seconds=settings.confirmation_seconds)
        return _ask_again(agreed.total)

    order = _order_from(shown, cart, settings.sim_speed, now)
    db.add(order)
    agreed.state = "used"
    await clear(db, user_id)
    await db.execute(delete(GroupOrder).where(GroupOrder.host_id == user_id))
    await db.refresh(order, ["lines", "restaurant"])
    return order_view(order, now)


def _ask_again(total: int) -> Refusal:
    return Refusal(
        "SECOND_CONFIRMATION_REQUIRED",
        f"₹{total:,} is above ₹{SECOND_YES_ABOVE:,}, so this order needs a second yes. Nothing was ordered yet.",
        "Call preview_order again, ask the user to confirm the total once more, and use the new confirmation_id.",
        total=total,
    )


def _refuse_unless_orderable(cart: OpenCart) -> None:
    """The same checks as when each dish went in. The profile or the menu may have changed since."""
    if not cart.items:
        raise Refusal("CART_EMPTY", "The cart is empty.", "Add a dish with add_to_cart first.")
    objections = [(o, item) for item in cart.items for o in cart.objections(item.option, item.guest)]
    if objections:
        (code, _), first = objections[0]
        raise Refusal(
            code,
            " ".join(dict.fromkeys(sentence for (_, sentence), _ in objections)) + " Nothing was ordered.",
            "Take these dishes out with update_cart_item, quantity 0, and choose something else.",
            dish_id=first.option.dish.id,
        )


def _preview_view(cart: OpenCart, said_yes_once: bool, expires_at: datetime) -> PreviewView:
    seen = cart_view(cart)
    assert seen.restaurant is not None
    assert seen.eta_minutes is not None
    big = seen.total > SECOND_YES_ABOVE
    warnings = []
    if cart.over_budget:
        warnings.append(f"₹{seen.total:,} is above your usual budget of ₹{seen.budget:,}.")
    if unlabelled := sorted(cart.eater.avoid_other):
        warnings.append(f"The menus do not label {', '.join(unlabelled)}. Only the dish names were checked for it.")
    if big and said_yes_once:
        question = f"Please confirm once more, because this is a large order. Place it for ₹{seen.total:,}?"
    elif big:
        question = f"This comes to ₹{seen.total:,}, which is above ₹{SECOND_YES_ABOVE:,}. Do you want to order it?"
    else:
        question = f"Place this order for ₹{seen.total:,}?"
    return PreviewView(
        confirmation_id="cnf_" + secrets.token_hex(12),
        expires_at=expires_at,
        restaurant=seen.restaurant,
        items=seen.items,
        item_count=seen.item_count,
        total=seen.total,
        eta_minutes=seen.eta_minutes,
        deliver_to=cart.user.deliver_to,
        budget=seen.budget,
        over_budget=seen.over_budget,
        requires_second_confirmation=big,
        is_second_confirmation=big and said_yes_once,
        warnings=warnings,
        question=question,
    )


def _order_from(shown: PreviewView, cart: OpenCart, speed: float, now: datetime) -> Order:
    """Written from what was shown, so the order is exactly what the user agreed to."""
    prep = slowest_prep(item.option.dish.prep_minutes for item in cart.items)
    journey = plan_journey(now, prep, shown.eta_minutes, speed)
    return Order(
        id="ORD-" + "".join(secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(8)),
        user_id=cart.user.id,
        confirmation_id=shown.confirmation_id,
        restaurant_id=shown.restaurant.restaurant_id,
        total=shown.total,
        deliver_to=shown.deliver_to,
        eta_minutes=shown.eta_minutes,
        sim_speed=speed,
        placed_at=journey.placed_at,
        accepted_at=journey.accepted_at,
        preparing_at=journey.preparing_at,
        out_for_delivery_at=journey.out_for_delivery_at,
        delivered_at=journey.delivered_at,
        lines=[
            OrderLine(
                dish_id=line.dish_id,
                name=line.name,
                unit_price=line.unit_price,
                quantity=line.quantity,
                added_by=line.added_by,
            )
            for line in shown.items
        ],
    )
