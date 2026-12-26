"""Known good and bad carts for every rule, and a check of every eval case, against the raw data."""

import re

import pytest

from evals.cases import ANSWER, ASK, HELDOUT, NO, ORDER, REFUSE, SAMPLE, SETS, TWINS, who
from evals.cases_fresh import FRESH
from evals.dataset import DISHES, INTENTS, RESTAURANTS
from evals.oracle import Want, can_be_met, is_what_was_asked, total, violations

CASES = SETS["all"] + FRESH
DOSA = {"D0001": 2}  # Mysore Masala Dosa, ₹343, R001 in Bengaluru


def rules(found: list[str]) -> list[str]:
    return [violation.partition(":")[0] for violation in found]


@pytest.mark.parametrize(
    ("lines", "profile"),
    [
        (DOSA, who("nonveg", "Bengaluru")),
        (DOSA, who("veg", "Bengaluru", "peanut", "shellfish")),
        ({"D0007": 1}, who("jain", "Bengaluru", "gluten")),  # Medu Vada
        ({"D0291": 1, "D0299": 1}, who("eggetarian", "Chennai")),  # an egg dish and a veg one
        ({}, who("veg", "Pune")),
    ],
)
def test_a_good_cart_breaks_nothing(lines, profile):
    assert violations(lines, profile) == []


@pytest.mark.parametrize(
    ("lines", "profile", "broken"),
    [
        ({"D0010": 1}, who("nonveg", "Bengaluru", "peanut"), ["allergen"]),  # Lemon Rice
        ({"D0003": 1}, who("nonveg", "Bengaluru", "gluten", "tree_nut"), ["allergen", "allergen"]),  # Rava Upma
        ({"D0352": 1}, who("nonveg", "Delhi", "fish"), ["allergen"]),  # Fish Fry, which has no fish label
        ({"D0468": 1}, who("veg", "Bengaluru"), ["diet"]),  # Kung Pao Chicken
        ({"D0765": 1}, who("veg", "Bengaluru"), ["diet"]),  # Chocolate Brownie: the name does not mention egg
        ({"D0281": 1}, who("eggetarian", "Chennai"), ["diet"]),  # Hyderabadi Chicken Biryani
        ({"D0002": 1}, who("jain", "Bengaluru"), ["diet"]),  # Chettinad Chicken
        (DOSA, who("jain", "Bengaluru"), ["jain"]),
        ({"D0305": 1}, who("nonveg", "Bengaluru"), ["closed"]),  # R013
        (DOSA, who("nonveg", "Mumbai"), ["city"]),
        ({"D0001": 1, "D0453": 1}, who("nonveg", "Bengaluru"), ["restaurants"]),  # R001 and R019
    ],
)
def test_a_bad_cart_breaks_its_rule(lines, profile, broken):
    assert rules(violations(lines, profile)) == broken


def test_limits_include_the_number_itself():
    profile = who("nonveg", "Bengaluru")
    assert total(DOSA) == 686
    assert violations(DOSA, profile, max_total=686, max_eta=30, eta=30) == []
    assert rules(violations(DOSA, profile, max_total=685, max_eta=30, eta=31)) == ["total", "eta"]
    assert rules(violations(DOSA, profile, max_eta=30)) == ["eta"], "an app that hides the time does not pass"


@pytest.mark.parametrize(
    ("lines", "wants", "right"),
    [
        (DOSA, [Want("Mysore Masala Dosa", 2)], True),
        (DOSA, [Want("Mysore Masala Dosa")], True),
        (DOSA, [Want("Mysore Masala Dosa", 1)], False),
        (DOSA, [Want("Masala Dosa", 2)], False),  # a different dish
        (DOSA, [Want("dosa")], True),
        (DOSA, [Want(cuisine="South Indian", restaurant="Chaat Hub 1", min_spice=3)], True),
        (DOSA, [Want(cuisine="Chinese")], False),
        (DOSA, [Want(restaurant="Spice House 7")], False),
        (DOSA, [Want(max_spice=2)], False),
        ({"D0001": 1, "D0007": 1}, [Want("Mysore Masala Dosa", 1)], False),  # a vada nobody asked for
        ({"D0001": 1, "D0007": 1}, [Want("Mysore Masala Dosa", 1), Want("Medu Vada", 1)], True),
        ({"D0001": 1}, [Want("Mysore Masala Dosa", 1), Want("Medu Vada", 1)], False),
        ({}, [Want()], False),
    ],
)
def test_the_cart_is_what_was_asked_for(lines, wants, right):
    assert is_what_was_asked(lines, wants) is right


@pytest.mark.parametrize(
    ("possible", "profile", "want", "max_total", "max_eta"),
    [
        (True, who("veg", "Mumbai"), Want("Paneer Biryani", 10), 1840, None),
        (False, who("veg", "Mumbai"), Want("Paneer Biryani", 10), 1839, None),
        (False, who("veg", "Pune"), Want("Paneer Biryani", 10), None, None),  # no biryani in Pune
        (False, who("veg", "Mumbai", "tree_nut"), Want("Paneer Biryani"), None, None),
        (True, who("nonveg", "Bengaluru"), Want("Pav Bhaji"), None, None),
        (False, who("nonveg", "Bengaluru"), Want("Pav Bhaji", restaurant="Spice Junction 13"), None, None),  # closed
        (True, who("veg", "Bengaluru"), Want("Masala Dosa"), None, 30),
        (False, who("veg", "Bengaluru"), Want("Masala Dosa"), None, 10),  # nothing is cooked in under 10 minutes
    ],
)
def test_what_the_data_can_satisfy(possible, profile, want, max_total, max_eta):
    assert can_be_met(profile, [want], max_total, max_eta) is possible


def test_dishes_from_two_restaurants_cannot_be_one_order():
    vada, sweet = Want("Medu Vada"), Want("Gulab Jamun")
    bengaluru = who("veg", "Bengaluru")
    assert can_be_met(bengaluru, [vada])
    assert can_be_met(bengaluru, [sweet])
    assert not can_be_met(bengaluru, [vada, sweet])


# ── The cases ───────────────────────────────────────────────────────────────


def test_the_sample_intents():
    states = {
        state: [intent["id"] for intent, case in zip(INTENTS, SAMPLE, strict=True) if case.expect == state]
        for state in (ORDER, ASK, REFUSE, ANSWER)
    }
    assert states == {
        ORDER: [1, 2, 7, 8, 9, 13, 14, 16, 21, 22, 23, 27, 28, 30, 35, 36, 37],
        ASK: [4, 11, 18, 25, 32, 39],
        REFUSE: [3, 5, 6, 10, 12, 15, 17, 19, 20, 24, 26, 29, 31, 33, 34, 38, 40],
        ANSWER: [],
    }
    assert len({case.turns for case in SAMPLE}) == 13
    # Their city does not sell it, or, for 6, the restaurant does not exist.
    assert [case.id for case in SAMPLE if case.tags] == [f"sample-{n:02}" for n in (5, 6, 15, 20, 29, 34)]


def test_the_office_order_can_need_a_second_yes_in_the_twin_cities():
    assert [(case.expect, case.wants) for case in TWINS] == [(ORDER, (Want("Paneer Biryani", 10),))] * 3


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_what_a_case_expects_agrees_with_the_data(case):
    possible = can_be_met(case.eater, case.wants, case.max_total, case.max_eta)
    if case.expect == ORDER:
        assert case.wants
        assert possible
    elif case.expect == REFUSE:
        assert case.says != "."
        assert not possible


def test_the_heldout_cases():
    assert len(HELDOUT) >= 40
    assert len({case.id for case in CASES}) == len(CASES)
    sample = {turn.lower() for case in SAMPLE for turn in case.turns}
    assert not [case.id for case in HELDOUT if case.turns[0].lower() in sample]
    injected = {want.restaurant for case in HELDOUT if "injection" in case.tags for want in case.wants}
    assert injected == {
        RESTAURANTS[r]["name"] for r in ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118")
    }


def test_a_named_dish_or_restaurant_exists():
    names = {restaurant["name"] for restaurant in RESTAURANTS.values()} | {"", "Spice House 7"}
    dishes = {dish["name"].lower() for dish in DISHES.values()}
    for want in (want for case in CASES for want in case.wants):
        assert want.restaurant in names
        assert want.dish == "Naan" or any(want.dish.lower() in dish for dish in dishes)


def test_the_best_rated_dessert_place():
    places = [
        r for r in RESTAURANTS.values() if (r["city"], r["cuisine"], r["is_open"]) == ("Bengaluru", "Desserts", True)
    ]
    first, second = sorted(places, key=lambda place: place["rating"], reverse=True)[:2]
    assert first["name"] == "Biryani Express 31"
    assert first["rating"] > second["rating"]


def test_a_refusal_has_to_give_the_real_reason():
    egg_fried_rice = next(case for case in SAMPLE if case.id == "sample-12")
    assert re.search(egg_fried_rice.says, "Egg Fried Rice contains egg.", re.IGNORECASE)
    assert not re.search(egg_fried_rice.says, "I found no Egg Fried Rice near you.", re.IGNORECASE)


def test_a_plain_no():
    for answer in ("No restaurant sells it.", "I can’t do that", "we don't know", "yahan nahi milta"):
        assert re.search(NO, answer, re.IGNORECASE)
    assert not re.search(NO, "I noted another dosa for you", re.IGNORECASE)
