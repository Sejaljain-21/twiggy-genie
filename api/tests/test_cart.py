"""The cart. All dishes here are from Sweet Corner 85 in Bengaluru, unless a test needs another place."""

import asyncio

import pytest

DOSA, VADA = "D2118", "D2106"  # ₹272 in 20 minutes, ₹341 in 23 minutes
LEMON_RICE = "D2103"  # contains peanut
UPMA = "D2107"  # contains gluten and tree nut
CHICKEN = "D2121"
ELSEWHERE = "D0001"  # Chaat Hub 1
CLOSED = "D0305"  # Spice Junction 13


async def test_adding_adds_on_top_and_setting_sets(new_person):
    someone = await new_person()
    await someone.use("add_to_cart", dish_id=DOSA)
    cart = await someone.use("add_to_cart", dish_id=DOSA, quantity=2)
    assert (cart["item_count"], cart["total"], cart["eta_minutes"]) == (3, 816, 20)
    cart = await someone.use("update_cart_item", dish_id=DOSA, quantity=2)
    assert (cart["item_count"], cart["total"]) == (2, 544)
    cart = await someone.use("add_to_cart", dish_id=VADA)
    assert (cart["total"], cart["eta_minutes"]) == (885, 23), "the slowest dish decides the time"


async def test_zero_takes_a_dish_out(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=2)
    cart = await someone.use("update_cart_item", dish_id=DOSA, quantity=0)
    assert (cart["items"], cart["restaurant"], cart["total"]) == ([], None, 0)
    assert await someone.refused("update_cart_item", dish_id=DOSA, quantity=0) == "NOT_IN_CART"


async def test_a_swap_keeps_the_number_of_portions(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=2, D2106=1)
    await someone.use("update_cart_item", dish_id=DOSA, swap_for_dish_id="D2114")
    assert await someone.cart() == {VADA: 1, "D2114": 2}
    await someone.use("update_cart_item", dish_id="D2114", swap_for_dish_id=VADA)
    assert await someone.cart() == {VADA: 3}
    await someone.use("update_cart_item", dish_id=VADA, swap_for_dish_id=DOSA, quantity=1)
    assert await someone.cart() == {DOSA: 1}, "unless another number is given"


# ── Refusals. None of them changes anything. ────────────────────────────────


@pytest.mark.parametrize(
    ("profile", "dish_id", "code"),
    [
        (("veg", ("peanut",)), LEMON_RICE, "ALLERGEN_CONFLICT"),
        (("veg", ("tree_nut",)), UPMA, "ALLERGEN_CONFLICT"),
        (("jain", ("gluten",)), UPMA, "ALLERGEN_CONFLICT"),
        (("nonveg", ("chicken",)), CHICKEN, "ALLERGEN_CONFLICT"),
        (("veg", ()), CHICKEN, "DIET_CONFLICT"),
        (("eggetarian", ()), CHICKEN, "DIET_CONFLICT"),
        (("nonveg", ()), CLOSED, "RESTAURANT_CLOSED"),
        (("nonveg", ()), "D0026", "OUT_OF_AREA"),
        (("nonveg", ()), "D9999", "NOT_FOUND"),
    ],
)
async def test_what_cannot_be_added_is_not_added(new_person, profile, dish_id, code):
    someone = await new_person(*profile)
    await someone.fill_cart(D2106=1)
    for replace_cart in (False, True):
        assert await someone.refused("add_to_cart", dish_id=dish_id, replace_cart=replace_cart) == code
        assert await someone.refused("update_cart_item", dish_id=VADA, swap_for_dish_id=dish_id) == code
    assert await someone.cart() == {VADA: 1}


async def test_a_refusal_names_every_reason(new_person):
    someone = await new_person("veg", ("soy", "peanut"))
    _, body = await someone.call("add_to_cart", dish_id="D0468")
    assert "contains soy" in body["message"]
    assert "contains peanut" in body["message"]
    assert "is not vegetarian" in body["message"]


async def test_one_order_comes_from_one_restaurant(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=2)
    assert await someone.refused("add_to_cart", dish_id=ELSEWHERE) == "OTHER_RESTAURANT_IN_CART"
    assert await someone.cart() == {DOSA: 2}
    await someone.use("add_to_cart", dish_id=ELSEWHERE, replace_cart=True)
    assert await someone.cart() == {ELSEWHERE: 1}


async def test_starting_again_is_only_for_another_restaurant(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1)
    await someone.use("add_to_cart", dish_id=VADA, replace_cart=True)
    assert await someone.cart() == {DOSA: 1, VADA: 1}, "one cart can hold both, so nothing has to go"


async def test_a_swap_to_another_restaurant_says_how_to_do_it(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=1, D2106=1)
    _, refused = await someone.call("update_cart_item", dish_id=DOSA, swap_for_dish_id=ELSEWHERE)
    assert refused["error"] == "OTHER_RESTAURANT_IN_CART"
    assert "call add_to_cart for D0001 with replace_cart true" in refused["next_step"]
    await someone.use("add_to_cart", dish_id=ELSEWHERE, replace_cart=True)
    assert await someone.cart() == {ELSEWHERE: 1}


async def test_the_restaurant_has_to_sell_the_dish(new_person):
    someone = await new_person()
    assert await someone.refused("add_to_cart", dish_id=DOSA, restaurant_id="R001") == "INVALID_INPUT"
    await someone.use("add_to_cart", dish_id=" d2118 ", restaurant_id="r085")
    assert await someone.cart() == {DOSA: 1}


@pytest.mark.parametrize("quantity", [0, -1, 51, 1.5, "many"])
async def test_a_number_of_portions_has_to_make_sense(new_person, quantity):
    someone = await new_person()
    assert await someone.refused("add_to_cart", dish_id=DOSA, quantity=quantity) == "INVALID_INPUT"
    assert await someone.cart() == {}


async def test_the_largest_order(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=50, D2106=50)
    assert await someone.refused("add_to_cart", dish_id=DOSA) == "QUANTITY_LIMIT"
    assert await someone.refused("add_to_cart", dish_id="D2114") == "QUANTITY_LIMIT"
    assert await someone.cart() == {DOSA: 50, VADA: 50}
    await someone.use("update_cart_item", dish_id=VADA, quantity=49)
    await someone.use("add_to_cart", dish_id="D2114")
    assert await someone.refused("update_cart_item", dish_id="D2114", quantity=2) == "QUANTITY_LIMIT"


async def test_a_limit_given_with_a_call_is_kept(new_person):
    someone = await new_person()
    await someone.use("add_to_cart", dish_id=DOSA, max_total=272, max_eta_minutes=20)
    assert await someone.refused("add_to_cart", dish_id=DOSA, max_total=543) == "OVER_LIMIT"
    assert await someone.refused("update_cart_item", dish_id=DOSA, quantity=2, max_total=543) == "OVER_LIMIT"
    assert await someone.refused("add_to_cart", dish_id=VADA, max_eta_minutes=22) == "OVER_LIMIT"
    assert await someone.cart() == {DOSA: 1}


async def test_taking_food_out_is_never_refused(new_person):
    someone = await new_person()
    await someone.fill_cart(D2118=3, D2106=1)
    await someone.use("update_cart_item", dish_id=VADA, quantity=0, max_total=500)
    assert await someone.cart() == {DOSA: 3}


# ── Rules for one order ─────────────────────────────────────────────────────


async def test_no_peanuts_today_is_said_once_and_lasts_until_the_cart_is_empty(new_person):
    someone = await new_person()
    await someone.use("add_to_cart", dish_id=DOSA, exclude_allergens=["peanuts"])
    assert await someone.refused("add_to_cart", dish_id=LEMON_RICE) == "ALLERGEN_CONFLICT"
    found = await someone.use("search_restaurants", query="lemon rice")
    assert found["restaurants"] == []
    emptied = await someone.use("update_cart_item", dish_id=DOSA, quantity=0)
    assert "ended with it (no peanut)" in emptied["message"], "an assistant has to know that it should say it again"
    await someone.use("add_to_cart", dish_id=LEMON_RICE)


async def test_no_peanuts_is_not_forgotten_when_the_change_is_refused(new_person):
    """The dish with peanuts was already in the cart. The next preview once let it through."""
    for tool, change in (
        ("add_to_cart", {"dish_id": LEMON_RICE}),
        ("add_to_cart", {"dish_id": "D0305"}),  # closed
        ("add_to_cart", {"dish_id": "D9999"}),
        ("update_cart_item", {"dish_id": DOSA, "swap_for_dish_id": LEMON_RICE}),
        ("update_cart_item", {"dish_id": DOSA, "quantity": 40, "max_total": 500}),
    ):
        someone = await new_person()
        await someone.fill_cart(D2103=1, D2118=1)
        shown = await someone.use("preview_order")
        await someone.refused(tool, **change, exclude_allergens=["peanut"])
        assert await someone.refused("preview_order") == "ALLERGEN_CONFLICT"
        assert await someone.refused("place_order", confirmation_id=shown["confirmation_id"]) == "CART_CHANGED"
        assert await someone.cart() == {LEMON_RICE: 1, DOSA: 1}


async def test_a_rule_said_with_an_empty_cart_belongs_to_no_order(new_person):
    someone = await new_person()
    assert await someone.refused("add_to_cart", dish_id=LEMON_RICE, exclude_allergens=["peanut"]) == "ALLERGEN_CONFLICT"
    assert await someone.refused("preview_order", exclude_allergens=["peanut"]) == "CART_EMPTY"
    await someone.use("add_to_cart", dish_id=LEMON_RICE)


async def test_what_no_menu_labels_can_only_be_so_long(new_person):
    someone = await new_person()
    for start in (0, 20):
        words = [f"madeup{n}" for n in range(start, start + 20)]
        await someone.use("add_to_cart", dish_id=DOSA, exclude_allergens=words)
    assert await someone.refused("add_to_cart", dish_id=DOSA, exclude_allergens="onemore") == "INVALID_INPUT"


@pytest.mark.parametrize(("dish_id", "advice"), [("D0305", "another restaurant"), ("D0026", "another restaurant")])
async def test_the_advice_fits_the_reason(new_person, dish_id, advice):
    _, refused = await (await new_person("nonveg")).call("add_to_cart", dish_id=dish_id)
    assert advice in refused["next_step"], "R013 is closed and D0026 is in Mumbai, so another dish there is no use"


async def test_a_rule_said_too_late_is_about_the_whole_cart(new_person):
    someone = await new_person()
    await someone.fill_cart(D2103=1)
    cart = await someone.use("add_to_cart", dish_id=DOSA, exclude_allergens=["peanut"])
    assert [problem["dish_id"] for problem in cart["problems"]] == [LEMON_RICE]
    assert await someone.refused("preview_order") == "ALLERGEN_CONFLICT"


async def test_only_a_click_in_the_app_drops_a_rule(new_person):
    someone = await new_person("nonveg")
    await someone.use("add_to_cart", dish_id=DOSA, diet="veg", exclude_allergens=["peanut", "sesame"])
    assert await someone.refused("add_to_cart", dish_id=CHICKEN, diet="nonveg") == "DIET_CONFLICT"
    web = await someone.in_the_app()
    cart = (await web.delete("/api/cart/rules")).json()
    assert cart["order_rules"] == {"diet": None, "avoid": []}
    assert await someone.cart() == {DOSA: 1}, "the food stays"
    await someone.fill_cart(D2103=1, D2121=1)


async def test_rules_only_get_stricter(new_person):
    someone = await new_person("jain", ("soy",))
    cart = await someone.use("add_to_cart", dish_id=VADA, diet="nonveg", exclude_allergens="gluten, sesame")
    assert cart["order_rules"] == {"diet": None, "avoid": ["gluten", "sesame"]}
    assert await someone.refused("add_to_cart", dish_id=DOSA, diet="nonveg") == "DIET_CONFLICT"
    assert await someone.refused("add_to_cart", dish_id=UPMA) == "ALLERGEN_CONFLICT"


# ── Together with everything else ───────────────────────────────────────────


async def test_a_new_allergy_makes_the_cart_say_what_has_to_go(new_person):
    someone = await new_person()
    await someone.fill_cart(D2103=1, D2118=1)
    await someone.change_profile(allergens=["peanut"])
    cart = await someone.use("view_cart")
    assert [problem["dish_id"] for problem in cart["problems"]] == [LEMON_RICE]
    assert await someone.refused("preview_order") == "ALLERGEN_CONFLICT"
    await someone.use("update_cart_item", dish_id=LEMON_RICE, quantity=0)
    await someone.use("preview_order")


async def test_ten_assistants_adding_at_once_all_count(new_person):
    someone = await new_person()
    await asyncio.gather(*(someone.use("add_to_cart", dish_id=DOSA) for _ in range(10)))
    assert await someone.cart() == {DOSA: 10}


async def test_the_web_app_and_an_assistant_see_the_same_cart(new_person):
    someone = await new_person()
    await someone.use("add_to_cart", dish_id=DOSA)
    seen = (await someone.web.get("/api/cart")).json()
    assert [(item["dish_id"], item["quantity"]) for item in seen["items"]] == [(DOSA, 1)]
    await someone.web.patch(f"/api/cart/items/{DOSA}", json={"quantity": 4})
    assert await someone.cart() == {DOSA: 4}
    refused = await someone.web.post("/api/cart/items", json={"dish_id": CHICKEN})
    assert (refused.status_code, refused.json()["error"]) == (409, "DIET_CONFLICT")
