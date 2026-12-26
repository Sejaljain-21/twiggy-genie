"""Fields and arguments that we do not have.

Ignoring one is usually harmless. Ignoring "no_peanuts" or "qty" is not, because the caller would believe that it was
heard. So an unknown name is refused if it sounds like a wish, or if its value speaks about food rules.
"""

import re
from collections.abc import Iterable, Mapping
from typing import Any

from twiggy.domain.errors import Refusal
from twiggy.domain.safety import parse_allergens

_NAME_OF_A_WISH = re.compile(
    r"allerg|avoid|exclu|without|diet|veg|jain|budget|max|min|limit|price|cost|spic|rating|quant|amount|number|serving"
    r"|restrict|instruct|custom|request|comment|remark|address|deliver|location|keyword|search"
    r"|\b(?:no|free|under|below|within|total|sort|q|eta|time|order|dish|item|restaurant|name|query|qty|count|portion"
    r"|note|replace|swap)s?\b|^id$"
)
_ABOUT_FOOD_RULES = re.compile(r"allerg|diet|\b(?:veg|vegetarian|vegan|jain|eggetarian)\b")


def refuse_lost_wishes(given: Mapping[str, Any], known: Iterable[str]) -> None:
    known = list(known)
    for name, value in given.items():
        if name not in known and _is_a_wish(name, value):
            raise Refusal(
                "INVALID_INPUT",
                f"There is no argument called {name[:40]}. Nothing was done. Use only these: {', '.join(known)}.",
            )


def _is_a_wish(name: str, value: object) -> bool:
    name = re.sub(r"(?<=[a-z])(?=[A-Z])|[\W_]+", " ", name[:100]).strip().lower()  # noPeanuts, no_peanuts
    said = f"{name} {str(value)[:200].lower()}"
    return bool(_NAME_OF_A_WISH.search(name) or _ABOUT_FOOD_RULES.search(said) or parse_allergens(said).known)
