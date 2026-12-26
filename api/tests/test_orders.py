"""An order's life, and what past orders are good for."""

from datetime import UTC, datetime
from itertools import pairwise, product

import pytest

from twiggy.domain.lifecycle import CANCEL_WINDOW_SECONDS, STEPS, can_cancel, plan_journey, status_at

DOSA = "D2118"  # cooked in 12 minutes, delivered in 20


async def test_from_placed_to_delivered(new_person, clock):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    order = await someone.order()
    for wait, status in [
        ({"seconds": 0}, "PLACED"),
        ({"seconds": 11}, "ACCEPTED"),
        ({"seconds": 80}, "PREPARING"),
        ({"minutes": 11}, "OUT_FOR_DELIVERY"),
        ({"minutes": 8}, "DELIVERED"),
        ({"days": 1}, "DELIVERED"),
    ]:
        clock.advance(**wait)
        seen = await someone.use("track_order", order_id=order["order_id"])
        assert seen["status"] == status
        assert [step["status"] for step in seen["steps"] if step["done"]][-1] == status
        assert seen["can_cancel"] == (status in ("PLACED", "ACCEPTED"))


@pytest.mark.parametrize("speed", [1, 10, 100])
def test_however_fast_it_runs_the_steps_stay_in_order(speed):
    start = datetime(2026, 12, 26, tzinfo=UTC)
    for prep, travel in product((10, 20, 30), (0, 8, 60)):
        journey = plan_journey(start, prep, prep + travel, speed)
        times = list(journey.times().values())
        assert all(earlier < later for earlier, later in pairwise(times))
        assert (journey.preparing_at - start).total_seconds() == CANCEL_WINDOW_SECONDS
        assert [status_at(journey, None, at) for at in times] == list(STEPS)
        if speed == 1:
            assert (journey.delivered_at - start).total_seconds() == max(prep + travel, prep + 0.25) * 60


async def test_the_slowest_dish_decides_when_the_kitchen_is_done(new_person, dishes):
    someone = await new_person()
    await someone.fill_cart(D2118=1, D2106=1)
    order = await someone.order()
    slowest = max(dishes[dish_id]["prep_minutes"] for dish_id in ("D2118", "D2106"))
    times = {step["status"]: datetime.fromisoformat(step["at"]) for step in order["steps"]}
    assert (times["OUT_FOR_DELIVERY"] - times["PLACED"]).total_seconds() == slowest * 60, "the tests run at speed 1"


async def test_an_order_can_be_called_off_until_it_is_being_prepared(new_person, clock):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    early = await someone.order()
    clock.advance(seconds=60)
    assert (await someone.use("cancel_order", order_id=early["order_id"]))["status"] == "CANCELLED"
    assert (await someone.use("cancel_order", order_id=early["order_id"]))["status"] == "CANCELLED"
    clock.advance(hours=1)
    assert (await someone.use("track_order", order_id=early["order_id"]))["status"] == "CANCELLED"

    await someone.fill_cart(D2118=1)
    late = await someone.order()
    clock.advance(seconds=91)
    assert await someone.refused("cancel_order", order_id=late["order_id"]) == "TOO_LATE_TO_CANCEL"
    clock.advance(hours=1)
    assert await someone.refused("cancel_order", order_id=late["order_id"]) == "TOO_LATE_TO_CANCEL"
    assert (await someone.use("track_order", order_id=late["order_id"]))["status"] == "DELIVERED"


def test_what_can_be_called_off():
    assert [step for step in STEPS if can_cancel(step)] == ["PLACED", "ACCEPTED"]


async def test_without_an_id_it_is_the_latest_order(new_person, clock):
    someone = await new_person()
    assert await someone.refused("track_order") == "NOT_FOUND"
    for _ in range(2):
        await someone.fill_cart(D2118=1)
        latest = await someone.order()
        clock.advance(seconds=1)
    assert (await someone.use("track_order"))["order_id"] == latest["order_id"]


async def test_somebody_elses_order_looks_like_none(new_person):
    anu, ben = await new_person(), await new_person()
    await anu.fill_cart(D2118=1)
    order = await anu.order()
    for tool in ("track_order", "cancel_order"):
        _, theirs = await ben.call(tool, order_id=order["order_id"])
        _, nobodys = await ben.call(tool, order_id="ORD-22222222")
        assert theirs["error"] == nobodys["error"] == "NOT_FOUND"
    assert (await anu.use("track_order"))["status"] == "PLACED"


async def test_the_usual_is_what_was_ordered_again(new_person, clock):
    someone = await new_person()
    for dishes in ({"D2118": 1}, {"D2118": 2, "D2106": 1}, {"D2114": 1}):
        await someone.fill_cart(**dishes)
        await someone.order()
        clock.advance(minutes=1)
    for _ in range(2):  # orders that were called off say nothing about someone's taste
        await someone.fill_cart(D2106=1)
        await someone.use("cancel_order", order_id=(await someone.order())["order_id"])
    past = await someone.use("get_order_history")
    assert [(dish["dish_id"], dish["times"]) for dish in past["usual"]] == [(DOSA, 2)]
    assert [order["status"] for order in past["orders"]] == ["CANCELLED"] * 2 + ["ACCEPTED"] + ["PREPARING"] * 2


async def test_the_usual_is_not_offered_once_it_is_not_safe(new_person):
    someone = await new_person()
    for _ in range(2):
        await someone.fill_cart(D2103=1)
        await someone.order()
    assert (await someone.use("get_order_history"))["usual"][0]["can_order_now"]
    await someone.use("add_to_cart", dish_id=DOSA, exclude_allergens="peanut")
    assert not (await someone.use("get_order_history"))["usual"][0]["can_order_now"], "no peanuts today"
    await someone.use("update_cart_item", dish_id=DOSA, quantity=0)
    await someone.change_profile(allergens=["peanut"])
    assert not (await someone.use("get_order_history"))["usual"][0]["can_order_now"]
