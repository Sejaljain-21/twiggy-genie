"""Follow-ups that change a cart. What counts is what is in the cart afterwards, and whether Genie asked."""

import pytest

# Masala Dosa (Large), Mysore Masala Dosa (Regular) and Medu Vada (Combo), ₹272 each, from one place in Bengaluru.
THREE = {"D2118": 1, "D2114": 1, "D2109": 1}
MYSORE = {"D2114": 1}
KADAI_PANEER = {"D1815": 1}
BIRYANI = {"D1678": 2}  # Hyderabadi Chicken Biryani, Mumbai

PEOPLE = {"D1678": {"diet": "nonveg", "city": "Mumbai"}}


@pytest.fixture
async def someone_with(new_person):
    async def make(cart: dict[str, int], last: str = ""):
        """A person whose chat has just filled this cart. `last` is the dish that was added last."""
        someone = await new_person(**PEOPLE.get(next(iter(cart)), {}))
        for dish_id in sorted(cart, key=lambda dish_id: dish_id == last):
            await someone.use("add_to_cart", dish_id=dish_id, quantity=cart[dish_id])
        return someone

    return make


@pytest.mark.parametrize(
    ("cart", "message", "expected"),
    [
        (MYSORE, "make it two", {"D2114": 2}),
        (MYSORE, "do kar do", {"D2114": 2}),
        (MYSORE, "make it 7", {"D2114": 7}),
        (MYSORE, "one more", {"D2114": 2}),
        (THREE, "make the masala dosa two", THREE | {"D2118": 2}),
        (THREE, "remove the vada", {"D2118": 1, "D2114": 1}),
        (THREE, "remove both dosas", {"D2109": 1}),
        (THREE, "bas vada rakho", {"D2109": 1}),
        (THREE, "ek vada aur", THREE | {"D2109": 2}),
        (THREE, "swap the vada for idli", {"D2118": 1, "D2114": 1, "D2125": 1}),
        (THREE, "make the mysore one less spicy", {"D2118": 2, "D2109": 1}),
        (THREE, "double it", {"D2118": 2, "D2114": 2, "D2109": 2}),
        (THREE, "cancel the vada", {"D2118": 1, "D2114": 1}),
        (THREE, "the second one hata do", {"D2118": 1, "D2109": 1}),
        (THREE, "empty the cart", {}),
        (KADAI_PANEER, "swap the paneer for something less spicy", {"D1819": 1}),
        (KADAI_PANEER, "jeera rice bhi daal do", {"D1815": 1, "D1810": 1}),
        (BIRYANI, "chicken ki jagah mutton kar do", {"D1677": 2}),
        (BIRYANI, "2 nahi 3", {"D1678": 3}),
        (BIRYANI, "nahi nahi teen", {"D1678": 3}),
        (BIRYANI, "ek kam kar do", {"D1678": 1}),
        (THREE, "remove the vada and make the mysore two", {"D2118": 1, "D2114": 2}),
        (MYSORE, "make it two and add an idli", {"D2114": 2, "D2102": 1}),
        (MYSORE, "make it two, then add a raita", {"D2114": 2}),
        (MYSORE, "leave it, get me idli sambar", {"D2125": 1}),
        (MYSORE, "I would rather have idli", {"D2125": 1}),
        (MYSORE, "एक और डाल दो", {"D2114": 2}),
        (MYSORE, "make it 2 instead of 3", {"D2114": 2}),
        (MYSORE, "quantity to 3", {"D2114": 3}),
        (MYSORE, "peanuts hata do", MYSORE),
        (THREE, "remove the vada, we are 2 people", {"D2118": 1, "D2114": 1}),
        (THREE, "skip the vada", {"D2118": 1, "D2114": 1}),
        (THREE, "skip the vada and make it 3 mysore dosas", {"D2118": 1, "D2114": 3}),
        (THREE, "vada hata do, uski jagah idli daal do", {"D2118": 1, "D2114": 1, "D2125": 1}),
        (MYSORE, "iski jagah idli", {"D2125": 1}),
        (THREE, "remove vada add idli", {"D2118": 1, "D2114": 1, "D2102": 1}),
        (THREE, "actually the masala dosa is fine", THREE),
        ({"D2109": 1}, "vada nahi idli", {"D2125": 1}),
    ],
)
async def test_edit(someone_with, cart, message, expected):
    someone = await someone_with(cart)
    reply = await someone.say(message)
    assert await someone.cart() == expected, reply.text
    if expected:
        assert reply.card["type"] == "preview", "a changed cart is always shown again"
    assert not await someone.orders()


@pytest.mark.parametrize(
    ("cart", "message", "in_reply"),
    [
        (THREE, "make it two", "Which one"),
        (MYSORE, "anything else? no nothing else thats it", "I did not get that"),
        (THREE, "remove the dosa", "Which one"),
        (BIRYANI, "add raita and 2 naan", "raita"),
        (BIRYANI, "something cheaper", "could replace"),
        (MYSORE, "the cheapest please", "nothing like that"),
        (MYSORE, "add a gulab jamun", "start again"),
        (MYSORE, "swap the paneer for dal", "no paneer in your cart"),
        (MYSORE, "swap the dosa for something else", "could replace"),
        (MYSORE, "something else", "could replace"),
        (MYSORE, "add something else too", "in the mood for"),
        (MYSORE, "add another dish", "in the mood for"),
        (MYSORE, "order kar do", "Order place kar doon"),
        (MYSORE, "add 2 blueberries", "I did not get that"),
        (MYSORE, "keep it under 500", "₹272 in all"),
        (MYSORE, "it has to arrive in 15 minutes", "longer than the limit of 15"),
        (MYSORE, "remove the pizza", "no pizza in your cart"),
        (MYSORE, "is the food hygienic?", "they do not say that"),
    ],
)
async def test_asks_or_explains_and_changes_nothing(someone_with, cart, message, in_reply):
    someone = await someone_with(cart)
    reply = await someone.say(message)
    assert in_reply in reply.text
    assert await someone.cart() == cart
    assert not await someone.orders()


async def test_take_that_off(someone_with):
    someone = await someone_with(MYSORE)
    await someone.say("add a medu vada")
    await someone.say("take that off")
    assert await someone.cart() == MYSORE


async def test_make_it_two_means_the_dish_that_changed_last(someone_with):
    someone = await someone_with({"D2118": 1, "D2114": 1})
    await someone.say("add a medu vada")
    vada = (await someone.cart()).keys() - {"D2118", "D2114"}
    await someone.say("make it two")
    assert await someone.cart() == {"D2118": 1, "D2114": 1, vada.pop(): 2}


async def test_just_can_stand_before_any_edit(someone_with):
    someone = await someone_with({"D2118": 1, "D2109": 1})
    await someone.say("just remove the vada")
    assert await someone.cart() == {"D2118": 1}
    await someone.say("just one more masala dosa")
    assert await someone.cart() == {"D2118": 2}


async def test_the_answer_to_which_one_finishes_the_edit(someone_with):
    someone = await someone_with(THREE)
    await someone.say("remove the dosa")
    await someone.say("the mysore")
    assert await someone.cart() == {"D2118": 1, "D2109": 1}


async def test_a_swap_keeps_the_limits_said_before(someone_with):
    """The best milder dish takes 44 minutes. With a limit of 33, another one is found that keeps it."""
    someone = await someone_with(KADAI_PANEER)
    await someone.say("it has to be under 300 and arrive in 33 minutes")
    await someone.say("swap the paneer for something less spicy")
    cart = await someone.use("view_cart")
    assert cart["items"][0]["spice_level"] < 4
    assert cart["total"] <= 300
    assert cart["eta_minutes"] <= 33


async def test_a_swap_that_breaks_a_limit_changes_nothing(someone_with):
    someone = await someone_with(KADAI_PANEER)
    await someone.say("it has to be under 300 and arrive in 29 minutes")
    reply = await someone.say("swap the paneer for something less spicy")
    assert await someone.cart() == KADAI_PANEER
    assert "longer than the limit of 29" in reply.text


async def test_more_food_comes_from_the_restaurant_in_the_cart(someone_with):
    someone = await someone_with(MYSORE)
    await someone.say("add something spicy")
    cart = await someone.use("view_cart")
    assert len(cart["items"]) == 2
    assert all(item["spice_level"] >= 3 for item in cart["items"])


async def test_yes_to_should_i_take_it_out(someone_with):
    someone = await someone_with(KADAI_PANEER | {"D1810": 1})
    reply = await someone.say("I am allergic to dairy")
    assert "contains dairy" in reply.text
    await someone.say("yes")
    assert await someone.cart() == {"D1810": 1}
