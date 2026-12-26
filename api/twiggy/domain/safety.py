"""The only place that decides whether a dish may be served to a person.

Every way into a cart or an order (MCP tools, the web app, a friend's group link, the preview, the final placement)
calls problems(). There is deliberately no override argument, so nothing a user, a model or a restaurant writes can
talk this function into saying yes.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal, NamedTuple, get_args

from twiggy.domain.errors import Refusal
from twiggy.domain.words import with_breaks

Diet = Literal["jain", "veg", "eggetarian", "nonveg"]
"""Ordered from strictest to loosest. Each diet allows everything the one before it allows."""

Allergen = Literal["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]
"""The allergens the menus label."""

DIETS: tuple[Diet, ...] = get_args(Diet)
ALLERGENS: tuple[Allergen, ...] = get_args(Allergen)


@dataclass(frozen=True)
class DishFacts:
    """All that the rules look at."""

    name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]


@dataclass(frozen=True)
class Eater:
    """What the person who will eat this can have."""

    diet: Diet
    avoid: frozenset[Allergen] = frozenset()
    avoid_other: frozenset[str] = frozenset()
    """Things the menus do not label, such as fish or sesame. All we can check is the dish's name."""


@dataclass(frozen=True)
class Problem:
    kind: Literal["allergen", "diet"]
    reason: str


def problems(dish: DishFacts, eater: Eater) -> list[Problem]:
    """Every reason this person must not be served this dish. An empty list means it is allowed."""
    found = [
        Problem("allergen", f"contains {allergen_label(a)}")
        for a in ALLERGENS
        if a in eater.avoid and a in dish.allergens
    ]
    found += [
        Problem("allergen", f"is made with {word}") for word in sorted(eater.avoid_other) if _names(dish.name, word)
    ]
    if broken := _breaks_diet(dish, eater.diet):
        found.append(Problem("diet", broken))
    return found


def _breaks_diet(dish: DishFacts, diet: Diet) -> str | None:
    if diet == "nonveg":
        return None
    if diet == "eggetarian":
        return None if dish.veg_type in ("veg", "egg") else "is not eggetarian"
    # Vegetarian and Jain: only "veg" passes, so an unknown label is refused rather than guessed.
    if dish.veg_type != "veg":
        return "contains egg, so it is not vegetarian" if dish.veg_type == "egg" else "is not vegetarian"
    if diet == "jain" and dish.jain_friendly is not True:
        return "is not Jain-friendly"
    return None


def _names(dish_name: str, word: str) -> bool:
    words = f" {' '.join(re.findall(r'[^\W_]+', dish_name.lower()))} "
    return any(f" {word}{ending} " in words for ending in ("", "s", "es"))


def strictest(*diets: Diet | None) -> Diet | None:
    return next((diet for diet in DIETS if diet in diets), None)


def tighten(
    eater: Eater,
    diet: Diet | None = None,
    avoid: Iterable[Allergen] = (),
    avoid_other: Iterable[str] = (),
) -> Eater:
    """A request may narrow what someone eats for one order. It can never widen their profile."""
    return Eater(
        diet=strictest(eater.diet, diet) or eater.diet,
        avoid=eater.avoid | frozenset(avoid),
        avoid_other=eater.avoid_other | frozenset(avoid_other),
    )


# ── Reading what people write ───────────────────────────────────────────────

DIET_LABELS: dict[Diet, str] = {
    "jain": "Jain",
    "veg": "Vegetarian",
    "eggetarian": "Eggetarian",
    "nonveg": "Non-vegetarian",
}

_ALLERGEN_WORDS: dict[Allergen, str] = {
    "peanut": "peanut nut",
    "tree_nut": "treenut cashew kaju almond badam walnut akhrot pistachio pista hazelnut pecan macadamia nut",
    "dairy": "dairy milk doodh lactose casein cheese cheddar mozzarella paneer butter buttermilk ghee curd dahi yogurt "
    "cream icecream malai whey khoya mawa",
    "gluten": "gluten wheat gehu maida atta flour bread suji rava semolina barley rye bulgur dalia celiac",
    "soy": "soy soya soybean tofu edamame miso",
    "egg": "egg mayonnaise albumen",
    "shellfish": "shellfish crustacean prawn crab lobster squid calamari clam mussel oyster scallop mollusc mollusk "
    "seafood",
}
"""Everyday words for each allergen, in the spelling of words.py. "Nuts" could be either kind, so it means both."""

_MEANINGS: dict[str, set[Allergen]] = {}
for _allergen, _words in _ALLERGEN_WORDS.items():
    for _word in _words.split():
        _MEANINGS.setdefault(_word, set()).add(_allergen)

_FISH = {"fish", "seafood"}
"""The menus sell Fish Fry but have no fish label."""

_AROUND_IT = frozenset(
    """no not non none nothing anything na nil without free to the a an any i am is have has can t cant cannot eat
    known severe severely bad badly mild food product avoid avoiding contain containing sensitive sensitivity reaction
    allergy allergie allergic allergen intolerance intolerant""".split()
)
"""Words that come with an allergy and are not part of its name: "I have a severe sesame allergy"."""

_MOST_AT_ONCE = 20
_LONGEST_LIST = 2_000

ALLERGEN_WORDS = frozenset(_MEANINGS) | _FISH


class AvoidList(NamedTuple):
    known: frozenset[Allergen]
    other: frozenset[str]


def parse_allergens(written: str | Iterable[str]) -> AvoidList:
    """Reads allergens the way people write them: "Peanuts", "tree_nut", "nuts and milk", "peanut allergy", "sesame"."""
    text = written if isinstance(written, str) else ",".join(written)
    if len(text) > _LONGEST_LIST:
        raise Refusal("INVALID_INPUT", "That list of allergies is too long to check.")
    known: set[Allergen] = set()
    other: set[str] = set()
    for part in re.split(r"[,+]|\b(?:and|or|aur|ya|with|plus|but)\b", with_breaks(text)):
        words = [singular(word) for word in re.findall(r"[^\W_]+", part)]  # whole ones: a coconut is not a nut
        words = [word for word in words if word not in _AROUND_IT]
        meaning = frozenset[Allergen]().union(*(_MEANINGS[word] for word in words if word in _MEANINGS))
        known |= meaning
        if _FISH & set(words):
            other.add("fish")
        elif not meaning and len(" ".join(words)) > 1:
            other.add(" ".join(words)[:30])
    if len(other) > _MOST_AT_ONCE:  # refused and not cut short, because what was cut would be served
        raise Refusal("INVALID_INPUT", f"That is more than {_MOST_AT_ONCE} things that no menu labels.")
    return AvoidList(frozenset(known), frozenset(other))


def singular(word: str) -> str:
    if word.endswith(("oes", "shes", "ches")):
        return word[:-2]
    return word if word.endswith(("ss", "us")) else word.removesuffix("s")


@dataclass(frozen=True)
class DietReading:
    diet: Diet
    avoid: frozenset[Allergen] = frozenset()


def parse_diet(written: str) -> DietReading | None:
    """Reads a diet the way people write it. Vegan is stored as vegetarian plus no dairy and no egg."""
    text = re.sub(r"[\s_-]+", " ", written.strip().lower())
    match text:
        case "vegan":
            return DietReading("veg", frozenset({"dairy", "egg"}))
        case "jain":
            return DietReading("jain")
        case "eggetarian" | "eggitarian" | "egg" | "ovo vegetarian":
            return DietReading("eggetarian")
        case "nonveg" | "non veg" | "non vegetarian" | "nonvegetarian":
            return DietReading("nonveg")
        case "veg" | "pure veg" | "vegetarian" | "pure vegetarian" | "shakahari":
            return DietReading("veg")
    return None


def allergen_label(allergen: str) -> str:
    return allergen.replace("_", " ")
