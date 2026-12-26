"""Orders after they are placed: following them, calling them off, and what they say about a person's taste."""

import math
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from twiggy.commerce.views import HistoryView, OrderItem, OrderShop, OrderStep, OrderView, UsualView
from twiggy.db.changes import announce
from twiggy.db.models import Dish, Order, OrderLine, User
from twiggy.domain.errors import Refusal
from twiggy.domain.labels import count
from twiggy.domain.lifecycle import CANCEL_WINDOW_SECONDS, Journey, Status, can_cancel, is_final, status_at
from twiggy.domain.safety import Eater, problems

STATUS_WORDS: dict[Status, str] = {
    "PLACED": "placed, and waiting for the restaurant to accept it",
    "ACCEPTED": "accepted by the restaurant",
    "PREPARING": "being prepared",
    "OUT_FOR_DELIVERY": "on its way",
    "DELIVERED": "delivered",
    "CANCELLED": "cancelled",
}


def journey_of(order: Order) -> Journey:
    return Journey(
        placed_at=order.placed_at,
        accepted_at=order.accepted_at,
        preparing_at=order.preparing_at,
        out_for_delivery_at=order.out_for_delivery_at,
        delivered_at=order.delivered_at,
    )


def order_view(order: Order, now: datetime) -> OrderView:
    journey = journey_of(order)
    status = status_at(journey, order.cancelled_at, now)
    steps = journey.times().items()
    reached = order.cancelled_at or now
    return OrderView(
        order_id=order.id,
        status=status,
        restaurant=OrderShop(
            restaurant_id=order.restaurant_id, name=order.restaurant.name, cuisine=order.restaurant.cuisine
        ),
        items=[
            OrderItem(
                dish_id=line.dish_id,
                name=line.name,
                quantity=line.quantity,
                unit_price=line.unit_price,
                line_total=line.quantity * line.unit_price,
                added_by=line.added_by,
            )
            for line in order.lines
        ],
        total=order.total,
        deliver_to=order.deliver_to,
        eta_minutes=order.eta_minutes,
        placed_at=order.placed_at,
        arrives_at=order.delivered_at,
        can_cancel=can_cancel(status),
        cancel_until=order.placed_at + timedelta(seconds=CANCEL_WINDOW_SECONDS),
        next_change_at=None if is_final(status) else next(at for _, at in steps if at > now),
        sim_speed=order.sim_speed,
        steps=[OrderStep(status=step, at=at, done=at <= reached) for step, at in steps],
    )


def status_sentence(order: OrderView, now: datetime) -> str:
    sentence = f"Order {order.order_id} from {order.restaurant.name} is {STATUS_WORDS[order.status]}."
    if order.next_change_at:
        minutes = math.ceil((order.arrives_at - now).total_seconds() / 60)
        sentence += f" It should be there in about {count(minutes, 'minute')}."
        if order.sim_speed != 1:
            sentence += f" (Deliveries are simulated, {order.sim_speed:g} times faster than real ones.)"
    return sentence


async def find_order(db: AsyncSession, user_id: UUID, order_id: str | None, lock: bool = False) -> Order:
    """The order with this id, or the latest one. Someone else's order looks exactly like one that does not exist."""
    mine = _newest_first(user_id)
    if order_id:
        mine = mine.where(Order.id == order_id.strip().upper())
    order = await db.scalar(mine.limit(1).with_for_update(of=Order) if lock else mine.limit(1))
    if order is None:
        what = f"There is no order {order_id[:20]}." if order_id else "Nothing has been ordered yet."
        raise Refusal("NOT_FOUND", what)
    return order


async def cancel(db: AsyncSession, user_id: UUID, order_id: str | None, now: datetime) -> Order:
    order = await find_order(db, user_id, order_id, lock=True)
    status = status_at(journey_of(order), order.cancelled_at, now)
    if status == "CANCELLED":
        return order  # asking twice is harmless
    if not can_cancel(status):
        raise Refusal(
            "TOO_LATE_TO_CANCEL",
            f"Order {order.id} is already {STATUS_WORDS[status]}, so it can no longer be cancelled.",
            order_id=order.id,
            status=status,
        )
    order.cancelled_at = now
    await announce(db, user_id)
    return order


async def recent_orders(db: AsyncSession, user_id: UUID, limit: int) -> list[Order]:
    return list(await db.scalars(_newest_first(user_id).limit(limit)))


async def orders_on_screen(db: AsyncSession, user_id: UUID, now: datetime) -> list[Order]:
    """Those still under way, and those that were or would have been delivered in the last ten minutes."""
    since = now - timedelta(minutes=10)
    return list(await db.scalars(_newest_first(user_id).where(Order.delivered_at > since).limit(20)))


async def history(db: AsyncSession, user: User, eater: Eater, limit: int, now: datetime) -> HistoryView:
    return HistoryView(
        orders=[order_view(order, now) for order in await recent_orders(db, user.id, limit)],
        usual=await usual_dishes(db, user, eater),
    )


async def usual_dishes(db: AsyncSession, user: User, eater: Eater) -> list[UsualView]:
    """What this person keeps coming back to, counted from their orders each time it is asked."""
    times = func.count(OrderLine.order_id.distinct()).label("times")
    last = func.max(Order.placed_at).label("last")
    counted = (
        select(OrderLine.dish_id, times, last)
        .join(Order, Order.id == OrderLine.order_id)
        .where(Order.user_id == user.id, Order.cancelled_at.is_(None), OrderLine.added_by.is_(None))
        .group_by(OrderLine.dish_id)
        .having(func.count(OrderLine.order_id.distinct()) >= 2)
        .subquery()
    )
    found = await db.execute(
        select(Dish, counted.c.times, counted.c.last)
        .join(counted, counted.c.dish_id == Dish.id)
        .join(Dish.restaurant)
        .options(contains_eager(Dish.restaurant))
        .order_by(counted.c.times.desc(), counted.c.last.desc())
        .limit(8)
    )
    return [
        UsualView(
            dish_id=dish.id,
            name=dish.name,
            veg_type=dish.veg_type,  # pyright: ignore[reportArgumentType]  (the column only holds these three)
            restaurant_id=dish.restaurant_id,
            restaurant_name=dish.restaurant.name,
            times=ordered,
            last_ordered_at=last_at,
            price=dish.price,
            can_order_now=dish.restaurant.is_open
            and dish.restaurant.city == user.city
            and not problems(dish.facts, eater),
        )
        for dish, ordered, last_at in found
    ]


def _newest_first(user_id: UUID) -> Select[Order]:
    return select(Order).where(Order.user_id == user_id).order_by(Order.placed_at.desc())
