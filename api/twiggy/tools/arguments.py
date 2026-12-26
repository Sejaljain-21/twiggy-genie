"""The arguments our tools take.

Language models fill these in, so each says what it is for, and small slips ("peanut, dairy" instead of a list, null
instead of nothing) are understood. An optional argument is published as its plain type: some clients cannot handle
"integer or null".
"""

import re
from typing import Annotated

from pydantic import BeforeValidator, Field
from pydantic.json_schema import SkipJsonSchema

from twiggy.commerce.cart import Limits
from twiggy.commerce.catalog import SortBy
from twiggy.domain.places import CITIES
from twiggy.domain.safety import parse_allergens
from twiggy.domain.sizes import MAX_PER_DISH
from twiggy.domain.words import CUISINES
from twiggy.people import need_diet

Nothing = SkipJsonSchema[None]
AtLeastOne = Annotated[int, Field(ge=1)]
Spice = Annotated[int, Field(ge=0, le=5)]
Stars = Annotated[float, Field(ge=0, le=5)]


def _as_list(value: object) -> object:
    return re.split(r"[,;]", value) if isinstance(value, str) else value


DishId = Annotated[str, Field(description="A dish_id from a search or a menu, such as D0001.")]
RestaurantId = Annotated[str, Field(description="A restaurant_id from a search, such as R001.")]
OptionalRestaurantId = Annotated[
    str | Nothing, Field(description="Not needed. If given, it has to be the restaurant that sells the dish.")
]
OrderId = Annotated[str, Field(description="An order_id, such as ORD-7K2M9QXA.")]
OptionalOrderId = Annotated[str | Nothing, Field(description="Leave out for the user's latest order.")]
Quantity = Annotated[int, Field(ge=1, le=MAX_PER_DISH, description="How many portions to add.")]
Portions = Annotated[int, Field(ge=0, le=MAX_PER_DISH)]
NewQuantity = Annotated[Portions | Nothing, Field(description="The new number of portions. 0 takes it out.")]
SwapFor = Annotated[str | Nothing, Field(description="The dish_id to have instead.")]
ConfirmationId = Annotated[str, Field(description="The confirmation_id from the preview the user said yes to.")]

Query = Annotated[
    str,
    Field(
        max_length=300,
        description="A dish, an ingredient or a restaurant name, such as 'masala dosa'. One dish at a time. "
        "Leave out to browse. "
        "Limits have their own arguments.",
    ),
]
Cuisine = Annotated[str | Nothing, Field(json_schema_extra={"enum": list(CUISINES)})]
CityName = Annotated[
    str | Nothing,
    Field(
        description="Not needed: food is delivered to the address in the user's profile, from the same city.",
        json_schema_extra={"enum": list(CITIES)},
    ),
]
VegOnly = Annotated[bool, Field(description="Only vegetarian dishes, whatever the profile says.")]
MaxPrice = Annotated[AtLeastOne | Nothing, Field(description="Highest price of one portion, in rupees.")]
MinRating = Annotated[Stars | Nothing, Field(description="Lowest restaurant rating, 0 to 5.")]
MinSpice = Annotated[Spice | Nothing, Field(description="Spicy is 3 or more, very spicy 4 or more.")]
MaxSpice = Annotated[Spice | Nothing, Field(description="Not too spicy is 2 or less, mild 1 or less.")]
OptionalSortBy = Annotated[SortBy | Nothing, Field(description="Best rated, cheapest or fastest first.")]
HowMany = Annotated[int, Field(ge=1, le=10, description="Most restaurants to return.")]
HowManyOrders = Annotated[int, Field(ge=1, le=20, description="Most orders to return.")]

# What a user can say for one order. These only ever make things stricter than the profile.
DietArg = Annotated[
    str | Nothing,
    Field(
        description="A stricter diet for this order. It cannot loosen the diet in the profile.",
        json_schema_extra={"enum": ["veg", "vegan", "jain", "eggetarian", "nonveg"]},
    ),
]
ExcludeAllergens = Annotated[
    list[str] | Nothing,
    BeforeValidator(_as_list),
    Field(
        description="What to avoid in this order, on top of the profile: peanut, tree nut, dairy, gluten, soy, egg, "
        "shellfish, or any other ingredient. Remembered for as long as there is food in the cart."
    ),
]
_EVERY_TIME = "It is checked in this call only, so pass it every time, also to preview_order."
MaxTotal = Annotated[
    AtLeastOne | Nothing,
    Field(description=f"The user's limit for the whole order, in rupees. Refused if above it. {_EVERY_TIME}"),
]
MaxEta = Annotated[
    AtLeastOne | Nothing,
    Field(description=f"The user's limit for delivery, in minutes. Refused if it takes longer. {_EVERY_TIME}"),
]


def limits(
    diet: str | None, exclude_allergens: list[str] | None, max_total: int | None = None, max_eta: int | None = None
) -> Limits:
    eats, avoids = need_diet(diet) if diet else None, parse_allergens(exclude_allergens or [])
    return Limits(
        diet=eats.diet if eats else None,
        avoid=avoids.known | (eats.avoid if eats else frozenset()),
        avoid_other=avoids.other,
        max_total=max_total,
        max_eta_minutes=max_eta,
    )
