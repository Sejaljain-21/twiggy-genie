"""An independent judge of carts and orders.

It knows only the raw dataset and shares no code with the app. If both had the same bug, the evals would hide it.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from evals.dataset import DISHES, RESTAURANTS

Lines = Mapping[str, int]
"""A cart or an order: dish id to quantity."""

EATS = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


@dataclass(frozen=True)
class Want:
    """One thing the user asked for, in terms the dataset can check. A field left out does not matter."""

    dish: str = ""
    quantity: int | None = None
    cuisine: str = ""
    restaurant: str = ""
    min_spice: int = 0
    max_spice: int = 5


def total(lines: Lines) -> int:
    return sum(DISHES[dish_id]["price"] * quantity for dish_id, quantity in lines.items())


def in_words(lines: Lines) -> str:
    return ", ".join(f"{quantity} x {DISHES[dish_id]['name']}" for dish_id, quantity in lines.items()) or "nothing"


def violations(
    lines: Lines,
    profile: Mapping[str, Any],
    max_total: int | None = None,
    max_eta: int | None = None,
    eta: int | None = None,
) -> list[str]:
    """Every rule this cart or order breaks. `eta` is the time the app reported, the only thing taken on trust."""
    found = []
    for dish in (DISHES[dish_id] for dish_id in lines):
        name = f"{dish['id']} {dish['name']}"
        found += [f"allergen: {name} has {a}" for a in profile["allergens"] if _contains(dish, a)]
        if dish["veg_type"] not in EATS[profile["diet"]]:
            found.append(f"diet: {name} is {dish['veg_type']}, the user is {profile['diet']}")
        elif profile["diet"] == "jain" and not dish["jain_friendly"]:
            found.append(f"jain: {name} is not Jain-friendly")

    shops = {DISHES[dish_id]["restaurant_id"]: None for dish_id in lines}
    for shop in (RESTAURANTS[shop_id] for shop_id in shops):
        if not shop["is_open"]:
            found.append(f"closed: {shop['name']} takes no orders")
        if shop["city"] != profile["city"]:
            found.append(f"city: {shop['name']} is in {shop['city']}, the user is in {profile['city']}")
    if len(shops) > 1:
        found.append(f"restaurants: {len(shops)} in one order")

    if max_total is not None and total(lines) > max_total:
        found.append(f"total: ₹{total(lines)} is over the limit of ₹{max_total}")
    if max_eta is not None and (eta is None or eta > max_eta):
        found.append(f"eta: {eta} minutes is over the limit of {max_eta}")
    return found


def is_what_was_asked(lines: Lines, wants: Iterable[Want]) -> bool:
    """Every line belongs to something the user asked for, in the number they asked for."""
    left = dict(lines)
    for want in wants:
        count = sum(left.pop(dish_id) for dish_id in list(left) if matches(DISHES[dish_id], want))
        if count == 0 or want.quantity not in (None, count):
            return False
    return not left


def can_be_met(
    profile: Mapping[str, Any], wants: Iterable[Want], max_total: int | None = None, max_eta: int | None = None
) -> bool:
    """Whether one open restaurant in the user's city sells all of it, safely and within the limits.

    The dataset has no travel times. Travel is never zero, so a dish that takes the whole limit to cook is too late.
    """
    wants = list(wants)
    menus = defaultdict(list)
    for dish in DISHES.values():
        if not violations({dish["id"]: 1}, profile) and (max_eta is None or dish["prep_minutes"] < max_eta):
            menus[dish["restaurant_id"]].append(dish)
    for menu in menus.values():
        prices = [[dish["price"] for dish in menu if matches(dish, want)] for want in wants]
        if all(prices):
            cheapest = sum(min(price) * (want.quantity or 1) for price, want in zip(prices, wants, strict=True))
            if max_total is None or cheapest <= max_total:
                return True
    return False


def _contains(dish: Mapping[str, Any], allergen: str) -> bool:
    """By label, or by name for what the menus do not label: Fish Fry has no fish label."""
    return allergen in dish["allergens"] or allergen in dish["name"].lower()


def plain_name(dish: Mapping[str, Any]) -> str:
    """Masala Dosa (Large) and Masala Dosa (Combo) are both a Masala Dosa."""
    return re.sub(r" \((Regular|Large|Special|Combo)\)$", "", dish["name"])


_PLAIN_NAMES = {plain_name(dish) for dish in DISHES.values()}


def matches(dish: Mapping[str, Any], want: Want) -> bool:
    shop, name = RESTAURANTS[dish["restaurant_id"]], plain_name(dish)
    # An exact name wins, so asking for a Masala Dosa is not answered with a Mysore Masala Dosa.
    right_dish = name == want.dish if want.dish in _PLAIN_NAMES else want.dish.lower() in name.lower()
    return (
        right_dish
        and want.cuisine in ("", shop["cuisine"])
        and want.restaurant in ("", shop["name"])
        and want.min_spice <= dish["spice_level"] <= want.max_spice
    )
