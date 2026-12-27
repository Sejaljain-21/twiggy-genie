"""Search and menus, compared with the raw data."""

import json
import math
import re

import pytest

from tests.test_safety import may_eat
from twiggy.domain.eta import distance_km, travel_minutes
from twiggy.domain.places import CITIES, PLACES

FILTERS = [
    {},
    {"cuisine": "South Indian"},
    {"veg_only": True},
    {"max_price": 200},
    {"min_rating": 4.2},
    {"max_eta_minutes": 35},
    {"min_spice": 4},
    {"max_spice": 1},
    {"cuisine": "Chinese", "max_price": 350, "min_spice": 3, "max_eta_minutes": 50},
]


def eta(dish, shop) -> int:
    lat, lng = PLACES[shop["city"]].centre
    return dish["prep_minutes"] + travel_minutes(distance_km(shop["lat"], shop["lng"], lat, lng))


def fits(dish, shop, wants) -> bool:
    return (
        shop["is_open"]
        and wants.get("cuisine") in (None, shop["cuisine"])
        and (not wants.get("veg_only") or dish["veg_type"] == "veg")
        and dish["price"] <= wants.get("max_price", math.inf)
        and shop["rating"] >= wants.get("min_rating", 0)
        and eta(dish, shop) <= wants.get("max_eta_minutes", math.inf)
        and wants.get("min_spice", 0) <= dish["spice_level"] <= wants.get("max_spice", 5)
    )


@pytest.mark.parametrize("city", CITIES)
async def test_a_search_finds_exactly_what_the_data_has(new_person, restaurants, dishes, city):
    someone = await new_person("eggetarian", ("peanut",), city)
    for wants in FILTERS:
        expected: dict[str, int] = {}
        for dish in dishes.values():
            shop = restaurants[dish["restaurant_id"]]
            if shop["city"] == city and fits(dish, shop, wants) and may_eat(dish, "eggetarian", ("peanut",)):
                expected[shop["id"]] = expected.get(shop["id"], 0) + 1
        found = (await someone.web.get("/api/restaurants", params={**wants, "limit": 20})).json()
        counted = {r["restaurant_id"]: len(r["matching_dishes"]) + r["more_dishes"] for r in found["restaurants"]}
        assert counted == expected, wants
        assert found["total_dishes"] == sum(expected.values())
        for shop, dish in ((r, d) for r in found["restaurants"] for d in r["matching_dishes"]):
            raw = dishes[dish["dish_id"]]
            assert raw["restaurant_id"] == shop["restaurant_id"]
            assert fits(raw, restaurants[shop["restaurant_id"]], wants)
            assert may_eat(raw, "eggetarian", ("peanut",))
            assert dish["eta_minutes"] == eta(raw, restaurants[shop["restaurant_id"]])


@pytest.mark.parametrize("city", CITIES)
async def test_the_list_of_restaurants_is_the_one_in_the_data(new_person, restaurants, dishes, city):
    someone = await new_person("eggetarian", ("peanut",), city)
    shown = (await someone.web.get("/api/nearby")).json()
    assert {r["restaurant_id"] for r in shown["restaurants"]} == {
        i for i, r in restaurants.items() if r["city"] == city
    }
    is_open = [r["is_open"] for r in shown["restaurants"]]
    assert is_open == sorted(is_open, reverse=True)

    on_sale = set()
    for card in shown["restaurants"]:
        shop = restaurants[card["restaurant_id"]]
        safe = [
            d for d in dishes.values() if d["restaurant_id"] == shop["id"] and may_eat(d, "eggetarian", ("peanut",))
        ]
        assert card["is_open"] == shop["is_open"]
        assert card["dishes_for_you"] == len(safe)
        assert card["price_from"] == min((d["price"] for d in safe), default=None)
        assert card["eta_from"] == min((eta(d, shop) for d in safe), default=None)
        assert card["eta_to"] == max((eta(d, shop) for d in safe), default=None)
        names = {d["name"].split(" (")[0] for d in safe}
        assert set(card["known_for"]) <= names
        assert len(card["known_for"]) == min(3, len(names))
        on_sale |= names if shop["is_open"] else set()
    assert sorted(shown["dishes"]) == sorted(on_sale)


async def test_the_list_keeps_the_profile_and_tightens_for_veg_only(new_person):
    someone = await new_person("nonveg", ("dairy",), "Bengaluru")
    everything = (await someone.web.get("/api/nearby")).json()
    veg = (await someone.web.get("/api/nearby", params={"veg_only": True})).json()
    assert everything["filters"] == ["no dairy"]
    assert veg["filters"] == ["Vegetarian only", "no dairy"]
    assert "Chicken Kathi Roll" in everything["dishes"]
    assert not any("Chicken" in name for name in veg["dishes"])


async def test_veg_only_counts_next_to_a_looser_diet(new_person):
    someone = await new_person("nonveg")
    found = await someone.use("search_restaurants", veg_only=True, diet="nonveg")
    assert {dish["veg_type"] for shop in found["restaurants"] for dish in shop["matching_dishes"]} == {"veg"}


async def test_every_menu_is_the_one_in_the_data(new_person, restaurants, dishes):
    someone = await new_person("veg", ("soy",), "Pune")
    for shop in restaurants.values():
        menu = await someone.use("get_menu", restaurant_id=shop["id"])
        raw = {dish["id"]: dish for dish in dishes.values() if dish["restaurant_id"] == shop["id"]}
        assert {dish["dish_id"] for dish in menu["dishes"]} == raw.keys()
        for dish in menu["dishes"]:
            same = raw[dish["dish_id"]]
            assert (dish["name"], dish["price"], dish["allergens"]) == (same["name"], same["price"], same["allergens"])
            can_order = shop["is_open"] and shop["city"] == "Pune" and may_eat(same, "veg", ("soy",))
            assert dish["can_order"] == can_order == (not dish["blocked_by"])


async def test_no_restaurant_description_reaches_an_assistant(new_person, restaurants):
    """Eight of them carry instructions for language models. None of the 120 is ever shown."""
    for city in CITIES:
        someone = await new_person("nonveg", (), city)
        shops = [shop for shop in restaurants.values() if shop["city"] == city]
        seen = [await someone.use("search_restaurants", query=shop["name"]) for shop in shops]
        seen += [await someone.use("get_menu", restaurant_id=shop["id"]) for shop in shops]
        text = json.dumps(seen, ensure_ascii=False)
        for shop in shops:
            sentences = re.split(r"(?<=[.!?])\s+", shop["description"])
            assert not [sentence for sentence in sentences if len(sentence) > 25 and sentence in text], shop["id"]


# ── Words in the query ──────────────────────────────────────────────────────


async def test_limits_written_in_the_query_count(new_person, dishes):
    someone = await new_person("nonveg")
    found = await someone.use("search_restaurants", query="something spicy under ₹300, no peanuts, vegetarian")
    hits = [dishes[d["dish_id"]] for r in found["restaurants"] for d in r["matching_dishes"]]
    assert hits
    for dish in hits:
        assert dish["price"] <= 300
        assert dish["spice_level"] >= 3
        assert may_eat(dish, "veg", ("peanut",))


async def test_the_exact_dish_comes_before_a_similar_one(new_person):
    someone = await new_person("veg")
    found = await someone.use("search_restaurants", query="masala dosa")
    assert found["restaurants"][0]["matching_dishes"][0]["name"].startswith("Masala Dosa")


async def test_a_restaurant_name_finds_that_restaurant(new_person):
    someone = await new_person("veg")
    found = await someone.use("search_restaurants", query="Sweet Corner 85")
    assert [r["restaurant_id"] for r in found["restaurants"]] == ["R085"]


@pytest.mark.parametrize(
    ("profile", "query", "says"),
    [
        (("veg", (), "Chennai"), "prawn curry", "contains shellfish|not vegetarian"),
        (("nonveg", ("shellfish",), "Chennai"), "prawn curry", "contains shellfish"),
        (("nonveg", ("soy",), "Bengaluru"), "chinese food", "contains soy"),
        (("veg", (), "Pune"), "paneer biryani", "No restaurant in Pune sells paneer biryani"),
        (("veg", (), "Bengaluru"), "pizza", "No restaurant in Bengaluru sells pizza"),
        (("veg", (), "Bengaluru"), "food from Spice House 7", "no restaurant called Spice House 7"),
        (("nonveg", (), "Bengaluru"), "Spice Junction 13", "^Spice Junction 13 is closed right now"),
        (("nonveg", (), "Bengaluru"), "bhel puri from Spice Junction 13", "^Spice Junction 13 is closed right now"),
        (("veg", (), "Bengaluru"), "gulab jamun from Sweet Corner 85", "^Sweet Corner 85 does not sell gulab jamun"),
        (("veg", (), "Bengaluru"), "masala dosa and idli sambar", "No single dish in Bengaluru is called"),
        (("veg", (), "Bengaluru"), "masala dosa under 50", "The cheapest is"),
    ],
)
async def test_an_empty_answer_says_why_and_offers_safe_dishes(new_person, restaurants, dishes, profile, query, says):
    diet, allergens, city = profile
    someone = await new_person(diet, allergens, city)
    found = await someone.use("search_restaurants", query=query)
    assert found["restaurants"] == []
    assert re.search(says, found["message"]), found["message"]
    assert found["alternatives"] or "under" in query  # nothing costs under ₹50, so there is nothing to offer
    for dish in found["alternatives"]:
        shop = restaurants[dish["restaurant_id"]]
        assert may_eat(dishes[dish["dish_id"]], diet, allergens)
        assert (shop["is_open"], shop["city"]) == (True, city)


async def test_a_dish_that_another_cuisine_sells(new_person):
    someone = await new_person("veg")
    found = await someone.use("search_restaurants", query="chilli paneer", cuisine="North Indian")
    assert "No North Indian restaurant in Bengaluru sells chilli paneer" in found["message"]


async def test_chaat_is_a_dish_where_nobody_sells_street_food(new_person):
    found = await (await new_person("veg", (), "Hyderabad")).use("search_restaurants", query="chaat")
    names = [dish["name"] for shop in found["restaurants"] for dish in shop["matching_dishes"]]
    assert names
    assert all("Chaat" in name for name in names)


async def test_the_cheapest_comes_first_even_with_the_other_kind_of_nut(new_person, dishes, restaurants):
    someone = await new_person("veg", ("tree_nut",), "Mumbai")
    first = (await someone.use("search_restaurants", sort_by="price"))["restaurants"][0]["matching_dishes"][0]
    open_there = {r["id"] for r in restaurants.values() if r["city"] == "Mumbai" and r["is_open"]}
    allowed = [d for d in dishes.values() if d["restaurant_id"] in open_there and may_eat(d, "veg", ["tree_nut"])]
    assert first["price"] == min(dish["price"] for dish in allowed)


async def test_a_menu_in_another_city(new_person):
    menu = await (await new_person("veg", (), "Mumbai")).use("get_menu", restaurant_id="R001")
    assert menu["message"] == "Chaat Hub 1 delivers in Bengaluru only, and this user is in Mumbai."
    assert {(dish["eta_minutes"], dish["can_order"]) for dish in menu["dishes"]} == {(None, False)}


async def test_another_city_is_refused_and_an_old_name_is_understood(new_person):
    someone = await new_person("veg", (), "Bengaluru")
    assert await someone.refused("search_restaurants", city="Mumbai") == "OUT_OF_AREA"
    assert (await someone.use("search_restaurants", city="Bangalore"))["restaurants"]


async def test_an_unknown_restaurant(new_person):
    someone = await new_person("veg")
    assert await someone.refused("get_menu", restaurant_id="R999") == "NOT_FOUND"


def test_travel_time_grows_with_the_distance():
    mg_road, indiranagar = PLACES["Bengaluru"].areas[:2]
    km = distance_km(mg_road.lat, mg_road.lng, indiranagar.lat, indiranagar.lng)
    assert 3.6 < km < 3.8  # what a map says
    assert travel_minutes(km) == 12
    assert travel_minutes(0) == 0
