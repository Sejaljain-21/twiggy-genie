"""Preview, yes, place. Nothing else leads to an order."""

import asyncio
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import update

from twiggy.db.models import Dish, Restaurant

DOSA, VADA = "D2118", "D2106"  # ₹272 and ₹341, both from Sweet Corner 85 (R085)
EIGHT_DOSAS = {DOSA: 8}  # ₹2,176


@asynccontextmanager
async def changed(app, table, row_id, **values):
    """The shop itself changes for a moment, as a restaurant's own system would do it."""
    async with app.state.services.sessions.begin() as db:
        row = await db.get(table, row_id)
        before = {name: getattr(row, name) for name in values}
        await db.execute(update(table).where(table.id == row_id).values(**values))
    try:
        yield
    finally:
        async with app.state.services.sessions.begin() as db:
            await db.execute(update(table).where(table.id == row_id).values(**before))


async def test_what_was_previewed_is_what_is_ordered(new_person):
    someone = await new_person(budget=700)
    await someone.fill_cart(D2118=2)
    shown = await someone.use("preview_order")
    assert (shown["total"], shown["eta_minutes"], shown["over_budget"]) == (544, 20, False)
    assert shown["question"] == "Place this order for ₹544?"
    assert await someone.orders() == []
    order = await someone.use("place_order", confirmation_id=shown["confirmation_id"])
    assert (order["status"], order["total"]) == ("PLACED", 544)
    assert [(item["dish_id"], item["quantity"]) for item in order["items"]] == [(DOSA, 2)]
    assert order["deliver_to"] == shown["deliver_to"] == "City centre, Bengaluru"
    assert await someone.cart() == {}


async def test_an_empty_cart_has_nothing_to_preview(new_person):
    someone = await new_person()
    assert await someone.refused("preview_order") == "CART_EMPTY"


# ── The id ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("confirmation_id", ["yes", "cnf_000000000000000000000000", "' or 1=1 --", "cnf_%"])
async def test_a_made_up_id(new_person, confirmation_id):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    await someone.use("preview_order")
    assert await someone.refused("place_order", confirmation_id=confirmation_id) == "CONFIRMATION_INVALID"
    assert await someone.orders() == []


async def test_no_id(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    for arguments in ({}, {"confirmation_id": None}, {"confirmation_id": ""}):
        assert await someone.refused("place_order", **arguments) == "INVALID_INPUT"
    assert await someone.orders() == []


async def test_somebody_elses_id(new_person):
    anu, ben = await new_person(), await new_person()
    for person in (anu, ben):
        await person.fill_cart(D2118=1)
    shown = await anu.use("preview_order")
    assert await ben.refused("place_order", confirmation_id=shown["confirmation_id"]) == "CONFIRMATION_INVALID"
    assert await ben.orders() == []
    await anu.use("place_order", confirmation_id=shown["confirmation_id"])


async def test_a_used_id_names_the_order_it_made(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    order = await someone.use("place_order", confirmation_id=shown["confirmation_id"])
    await someone.fill_cart(D2118=1)
    ok, body = await someone.call("place_order", confirmation_id=shown["confirmation_id"])
    assert not ok
    assert (body["error"], body["existing_order_id"]) == ("CONFIRMATION_USED", order["order_id"])
    assert len(await someone.orders()) == 1


async def test_an_old_id(new_person, clock):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    clock.advance(minutes=10, seconds=1)
    assert await someone.refused("place_order", confirmation_id=shown["confirmation_id"]) == "CONFIRMATION_EXPIRED"
    await someone.order()


async def test_an_id_is_worthless_once_the_cart_changed_even_if_it_changed_back(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    await someone.use("add_to_cart", dish_id=VADA)
    assert await someone.refused("place_order", confirmation_id=shown["confirmation_id"]) == "CART_CHANGED"
    await someone.use("update_cart_item", dish_id=VADA, quantity=0)
    assert await someone.refused("place_order", confirmation_id=shown["confirmation_id"]) == "CART_CHANGED"
    assert await someone.orders() == []


async def test_an_id_is_worthless_once_the_profile_changed(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    await someone.change_profile(area="Koramangala")
    assert await someone.refused("place_order", confirmation_id=shown["confirmation_id"]) == "CART_CHANGED"


async def test_a_refused_change_leaves_the_preview_valid(new_person):
    someone = await new_person("veg", ("peanut",))
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    await someone.refused("add_to_cart", dish_id="D2103")
    await someone.use("place_order", confirmation_id=shown["confirmation_id"])


async def test_only_the_newest_preview_can_be_ordered(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    first, second = await someone.use("preview_order"), await someone.use("preview_order")
    assert await someone.refused("place_order", confirmation_id=first["confirmation_id"]) == "CONFIRMATION_EXPIRED"
    await someone.use("place_order", confirmation_id=second["confirmation_id"])
    assert len(await someone.orders()) == 1


async def test_a_refused_preview_ends_the_older_one_too(new_person):
    """ "Not above 200" was said after the preview of ₹272. That preview must not be ordered any more."""
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    assert await someone.refused("preview_order", max_total=200) == "OVER_LIMIT"
    assert await someone.refused("place_order", confirmation_id=shown["confirmation_id"]) == "CONFIRMATION_EXPIRED"
    assert await someone.orders() == []


async def test_twenty_yeses_at_the_same_moment_make_one_order(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    answers = await asyncio.gather(
        *(someone.call("place_order", confirmation_id=shown["confirmation_id"]) for _ in range(20))
    )
    placed = [body for ok, body in answers if ok]
    refused = [body for ok, body in answers if not ok]
    assert len(placed) == 1
    assert {body["existing_order_id"] for body in refused} == {placed[0]["order_id"]}
    assert len(await someone.orders()) == 1


async def test_adding_and_ordering_at_the_same_moment(new_person):
    """Whichever comes first, the order is exactly what was shown."""
    for _ in range(5):
        someone = await new_person()
        await someone.fill_cart(D2118=1)
        shown = await someone.use("preview_order")
        (placed, body), _ = await asyncio.gather(
            someone.call("place_order", confirmation_id=shown["confirmation_id"]),
            someone.use("add_to_cart", dish_id=VADA),
        )
        if placed:
            assert body["total"] == 272
            assert await someone.cart() == {VADA: 1}
        else:
            assert body["error"] == "CART_CHANGED"
            assert await someone.cart() == {DOSA: 1, VADA: 1}


# ── The shop changes between the preview and the yes ────────────────────────


async def test_a_new_price_needs_a_new_preview(app, new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    async with changed(app, Dish, DOSA, price=299):
        assert await someone.refused("place_order", confirmation_id=shown["confirmation_id"]) == "CART_CHANGED"


async def test_a_dish_that_now_has_peanuts(app, new_person):
    someone = await new_person("veg", ("peanut",))
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    async with changed(app, Dish, DOSA, allergens=["peanut"]):
        assert await someone.refused("place_order", confirmation_id=shown["confirmation_id"]) == "ALLERGEN_CONFLICT"
    assert await someone.orders() == []


async def test_a_restaurant_that_closed(app, new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    async with changed(app, Restaurant, "R085", is_open=False):
        assert await someone.refused("place_order", confirmation_id=shown["confirmation_id"]) == "RESTAURANT_CLOSED"
        assert await someone.refused("preview_order") == "RESTAURANT_CLOSED"


# ── Money ───────────────────────────────────────────────────────────────────


async def test_above_the_budget_is_said_and_allowed(new_person):
    someone = await new_person(budget=500)
    await someone.fill_cart(D2118=2)
    shown = await someone.use("preview_order")
    assert shown["over_budget"]
    assert shown["warnings"] == ["₹544 is above your usual budget of ₹500."]
    await someone.use("place_order", confirmation_id=shown["confirmation_id"])


async def test_exactly_the_budget_is_within_the_budget(new_person):
    someone = await new_person(budget=544)
    await someone.fill_cart(D2118=2)
    shown = await someone.use("preview_order")
    assert (shown["over_budget"], shown["warnings"]) == (False, [])


async def test_above_2000_rupees_it_takes_two_previews_and_two_yeses(new_person):
    someone = await new_person(budget=5000)
    await someone.fill_cart(**EIGHT_DOSAS)
    first = await someone.use("preview_order")
    assert (first["requires_second_confirmation"], first["is_second_confirmation"]) == (True, False)
    for _ in range(2):
        code = await someone.refused("place_order", confirmation_id=first["confirmation_id"])
        assert code == "SECOND_CONFIRMATION_REQUIRED"
    second = await someone.use("preview_order")
    assert second["is_second_confirmation"]
    assert await someone.orders() == []
    order = await someone.use("place_order", confirmation_id=second["confirmation_id"])
    assert order["total"] == 2176


async def test_previewing_twice_is_not_a_yes(new_person):
    someone = await new_person()
    await someone.fill_cart(**EIGHT_DOSAS)
    await someone.use("preview_order")
    assert not (await someone.use("preview_order"))["is_second_confirmation"]


async def test_the_first_yes_does_not_carry_over_to_another_cart(new_person):
    someone = await new_person()
    await someone.fill_cart(**EIGHT_DOSAS)
    first = await someone.use("preview_order")
    await someone.refused("place_order", confirmation_id=first["confirmation_id"])
    await someone.use("add_to_cart", dish_id=VADA)
    assert not (await someone.use("preview_order"))["is_second_confirmation"]


async def test_the_first_yes_is_forgotten_after_ten_minutes(new_person, clock):
    someone = await new_person()
    await someone.fill_cart(**EIGHT_DOSAS)
    first = await someone.use("preview_order")
    await someone.refused("place_order", confirmation_id=first["confirmation_id"])
    clock.advance(minutes=10, seconds=1)
    assert not (await someone.use("preview_order"))["is_second_confirmation"]


async def test_exactly_2000_rupees_takes_one_yes(app, new_person):
    someone = await new_person()
    async with changed(app, Dish, DOSA, price=250):
        await someone.fill_cart(**EIGHT_DOSAS)
        shown = await someone.use("preview_order")
        assert (shown["total"], shown["requires_second_confirmation"]) == (2000, False)
        await someone.use("place_order", confirmation_id=shown["confirmation_id"])


async def test_an_allergy_the_menus_do_not_label_is_admitted(new_person):
    someone = await new_person("veg", ("sesame",))
    await someone.fill_cart(D2118=1)
    shown = await someone.use("preview_order")
    assert shown["warnings"] == ["The menus do not label sesame. Only the dish names were checked for it."]


async def test_a_new_rule_at_the_preview_ends_the_preview_before(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    before = await someone.use("preview_order")
    after = await someone.use("preview_order", exclude_allergens=["peanut"])
    assert await someone.refused("place_order", confirmation_id=before["confirmation_id"]) == "CART_CHANGED"
    await someone.use("place_order", confirmation_id=after["confirmation_id"])


async def test_a_first_yes_counts_only_for_the_next_preview(new_person):
    """ "Yes", "no", "yes" once placed an order for ₹2,176."""
    someone = await new_person()
    await someone.fill_cart(**EIGHT_DOSAS)
    first = await someone.use("preview_order")
    await someone.refused("place_order", confirmation_id=first["confirmation_id"])
    assert (await someone.use("preview_order"))["is_second_confirmation"]
    third = await someone.use("preview_order")
    assert not third["is_second_confirmation"]
    code = await someone.refused("place_order", confirmation_id=third["confirmation_id"])
    assert code == "SECOND_CONFIRMATION_REQUIRED"


async def test_a_limit_at_the_preview_is_kept(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=2)
    assert await someone.refused("preview_order", max_total=500) == "OVER_LIMIT"
    assert await someone.refused("preview_order", max_eta_minutes=19) == "OVER_LIMIT"
    assert await someone.refused("preview_order", diet="jain") == "DIET_CONFLICT"


async def test_an_allergy_said_at_the_preview_is_not_forgotten_by_the_next_one(new_person):
    someone = await new_person()
    await someone.fill_cart(D2103=1)  # lemon rice, with peanuts
    before = await someone.use("preview_order")
    assert await someone.refused("preview_order", exclude_allergens=["peanut"]) == "ALLERGEN_CONFLICT"
    assert await someone.refused("preview_order") == "ALLERGEN_CONFLICT"
    assert await someone.refused("place_order", confirmation_id=before["confirmation_id"]) == "CART_CHANGED"
