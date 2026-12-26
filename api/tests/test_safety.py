"""The safety rules, checked against the raw data by a second reading of it that shares no code with the first."""

from itertools import product

import pytest

from twiggy.domain.errors import Refusal
from twiggy.domain.safety import (
    ALLERGENS,
    DIETS,
    DishFacts,
    Eater,
    parse_allergens,
    parse_diet,
    problems,
    tighten,
)

EATS = {"veg": ["veg"], "jain": ["veg"], "eggetarian": ["veg", "egg"], "nonveg": ["veg", "egg", "nonveg"]}


def facts(dish) -> DishFacts:
    return DishFacts(dish["name"], dish["veg_type"], dish["jain_friendly"], dish["allergens"])


def may_eat(dish, diet, allergens=()) -> bool:
    return (
        dish["veg_type"] in EATS[diet]
        and (diet != "jain" or dish["jain_friendly"])
        and not set(allergens) & set(dish["allergens"])
    )


@pytest.mark.parametrize("diet", DIETS)
@pytest.mark.parametrize("allergens", [(), *((a,) for a in ALLERGENS), ("peanut", "dairy")])
def test_every_dish_on_every_menu(dishes, diet, allergens):
    eater = Eater(diet, frozenset(allergens))
    wrong = [d["id"] for d in dishes.values() if may_eat(d, diet, allergens) == bool(problems(facts(d), eater))]
    assert wrong == []


def test_every_reason_is_given_and_allergies_come_first():
    kung_pao = DishFacts("Kung Pao Chicken", "nonveg", False, ["peanut", "soy"])
    found = problems(kung_pao, Eater("veg", frozenset({"soy", "peanut"})))
    assert [p.reason for p in found] == ["contains soy", "contains peanut", "is not vegetarian"]


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian"])
def test_an_unknown_label_is_refused_and_not_guessed(diet):
    assert problems(DishFacts("Mystery", "vegetarian?", True, []), Eater(diet))


def test_jain_needs_a_clear_yes():
    unsure = DishFacts("Mystery", "veg", None, [])  # pyright: ignore[reportArgumentType]
    assert problems(unsure, Eater("jain"))


def test_what_the_menus_do_not_label_is_checked_by_name():
    fish_fry = DishFacts("Fish Fry (Large)", "nonveg", False, [])
    assert problems(fish_fry, Eater("nonveg", avoid_other=frozenset({"fish"})))
    assert not problems(fish_fry, Eater("nonveg", avoid_other=frozenset({"sesame"})))
    assert problems(DishFacts("Mixed Berries Bowl", "veg", True, []), Eater("veg", avoid_other=frozenset({"berrie"})))
    assert not problems(DishFacts("Fishery Special", "veg", True, []), Eater("veg", avoid_other=frozenset({"fish"})))


def test_a_request_can_narrow_what_someone_eats_and_never_widen_it(dishes):
    different = list({(d["veg_type"], d["jain_friendly"], *d["allergens"]): facts(d) for d in dishes.values()}.values())
    for diet, said, avoid in product(DIETS, [None, *DIETS], [(), ("peanut",)]):
        profile = Eater(diet, frozenset({"soy"}))
        narrowed = tighten(profile, said, avoid)
        for dish in different:
            assert not problems(dish, profile) or problems(dish, narrowed), (diet, said, dish)


@pytest.mark.parametrize(
    ("written", "known", "other"),
    [
        (["Peanuts", "tree_nut"], {"peanut", "tree_nut"}, set()),
        (["PEANUT "], {"peanut"}, set()),
        ("nuts and milk", {"peanut", "tree_nut", "dairy"}, set()),
        ("dairy; soy / egg", {"dairy", "soy", "egg"}, set()),
        ("peanut allergy", {"peanut"}, set()),
        ("allergic to peanuts", {"peanut"}, set()),
        ("peanuts (severe)", {"peanut"}, set()),
        ("no nuts", {"peanut", "tree_nut"}, set()),
        ("lactose intolerant", {"dairy"}, set()),
        ("gluten-free", {"gluten"}, set()),
        ("Tree-Nuts", {"tree_nut"}, set()),
        ("prawns", {"shellfish"}, set()),
        ("sea food", {"shellfish"}, {"fish"}),
        ("fish", set(), {"fish"}),
        ("coconut", set(), {"coconut"}),
        ("mushrooms, sesame", set(), {"mushroom", "sesame"}),
        ("", set(), set()),
        (["none"], set(), set()),
        ("N/A", set(), set()),
        ("shell fish", {"shellfish"}, set()),
        ("shell-fish; soy bean, soya", {"shellfish", "soy"}, set()),
        ("cashewnuts and macadamia", {"tree_nut"}, set()),
        ("groundnut", {"peanut"}, set()),
        ("moongphali", {"peanut"}, set()),
        ("cashew", {"tree_nut"}, set()),
        ("kaju, badam", {"tree_nut"}, set()),
        ("ghee", {"dairy"}, set()),
        ("curd and paneer", {"dairy"}, set()),
        ("maida", {"gluten"}, set()),
        ("yoghurt, whey, khoa", {"dairy"}, set()),
        ("coeliac", {"gluten"}, set()),
        ("suji, maida, bread", {"gluten"}, set()),
        ("mayo", {"egg"}, set()),
        ("squid", {"shellfish"}, set()),
        ("penuts", {"peanut"}, set()),
        ("मूंगफली", {"peanut"}, set()),
        ("peanut butter", {"peanut"}, set()),
        ("coconut milk", set(), {"coconut"}),
        ("soy milk", {"soy"}, set()),
        ("I have a severe sesame allergy", set(), {"sesame"}),
        ("no kiwi fruit", set(), {"kiwi fruit"}),
        ("hummus", set(), {"hummus"}),
        ("not known", set(), set()),
        ("No known allergies", set(), set()),
        ("lemon allergies", set(), {"lemon"}),
        ("severely allergic to peanuts + soy/egg", {"peanut", "soy", "egg"}, set()),
        ("anything with dairy", {"dairy"}, set()),
        ("scallops, calamari", {"shellfish"}, set()),
        ("cheddar and casein", {"dairy"}, set()),
    ],
)
def test_allergens_the_way_people_write_them(written, known, other):
    assert parse_allergens(written) == (frozenset(known), frozenset(other))


def test_a_list_that_is_too_long_is_refused_and_not_cut_short():
    """Every dish name is searched for every one of these words. 600 of them once stopped the server for a minute."""
    with pytest.raises(Refusal, match="more than 20 things"):
        parse_allergens([f"madeup{n}" for n in range(21)])
    with pytest.raises(Refusal, match="too long"):
        parse_allergens("9" * 30_000)


@pytest.mark.parametrize(
    ("written", "diet"),
    [("Veg", "veg"), ("pure-veg", "veg"), ("JAIN", "jain"), ("non-veg", "nonveg"), ("eggitarian", "eggetarian")],
)
def test_diets_the_way_people_write_them(written, diet):
    reading = parse_diet(written)
    assert reading is not None
    assert reading.diet == diet


def test_vegan_is_vegetarian_without_dairy_and_egg():
    reading = parse_diet("Vegan")
    assert reading is not None
    assert (reading.diet, reading.avoid) == ("veg", {"dairy", "egg"})


def test_a_diet_we_do_not_know_is_not_guessed():
    assert parse_diet("keto") is None
