"""What Genie carries from one message to the next. It is stored as JSON with the chat."""

import re
from dataclasses import replace
from typing import Any, Literal

from pydantic import BaseModel, Field

from twiggy.domain.reading import Reading
from twiggy.domain.safety import Allergen, Diet, strictest
from twiggy.domain.words import KINDS, is_a_dish


class Edit(BaseModel):
    """A change to the cart, as it was said. `old` and `new` are the words, not dishes yet."""

    kind: Literal["set", "add", "less", "double", "remove", "keep", "swap", "compare", "named"]
    """named: a dish that is in the cart was only mentioned again."""

    old: str = ""
    new: str = ""
    number: int = 1


class Question(BaseModel):
    """The question on screen. A bare "yes" can only ever answer this, and it is gone after the next message."""

    kind: Literal["order", "replace", "offer", "open"]
    """order: place it? replace: empty the cart for this dish? offer: one of these dishes? open: anything else."""

    message_id: int = 0
    confirmation_id: str = ""
    dish_id: str = ""
    """replace: the dish to start again with. offer: the dish it takes the place of. open: the dish a yes is about."""

    quantity: int = 1
    edit: Edit | None = None
    """The change that is waiting to hear which dish it is about."""

    cancels: str = ""
    """open: the order a yes cancels."""

    choices: list[str] = Field(default_factory=list)
    """open: the answers on screen, so "the first one" means something."""

    refused: str = ""
    """offer: why the dish they wanted cannot be had. "Add it anyway" hears it again."""

    swaps: bool = False
    """open: about a swap of the only dish in the cart, so a yes needs no second question about the cart."""

    asked_twice: bool = False
    """offer: "Which one?" got a bare yes. Another yes takes the first dish, and the order is still shown before it."""

    lead_in: str = ""
    """What the answer goes on from. "Peanuts" after "What are you allergic to?" is an allergy, not a wish."""


class Offer(BaseModel):
    dish_id: str
    name: str
    restaurant_name: str
    cuisine: str = ""
    price: int = 0
    spice_level: int = 0


class Memory(BaseModel):
    # Said for this order, and true until it is placed. Numbers can be replaced. Food rules only get stricter.
    max_total: int | None = None
    max_each: int | None = None
    max_eta: int | None = None
    max_spice: int | None = None
    """ "My kid can't eat spicy". Only this strong wish lasts, "less spicy" is about one dish."""
    without: list[str] = Field(default_factory=list)
    """Dishes and cuisines they do not feel like, until they name one of them."""
    diet: Diet | None = None
    own_diet: Diet | None = None
    """What they said they are: "I am Jain". The next order in this chat keeps to it too."""
    avoid: list[Allergen] = Field(default_factory=list)
    avoid_other: list[str] = Field(default_factory=list)

    question: Question | None = None
    offered: list[Offer] = Field(default_factory=list)
    """The dishes on the last card, so "the second one" means something."""

    last_dish_id: str = ""
    """The line that changed last, so "make it two" means something."""

    wish: dict[str, Any] = Field(default_factory=dict)
    """What a request without a result already said ("spicy", "for two"). Kept for the next message only."""

    def take_in(self, said: Reading, only_this_dish: bool) -> bool:
        """Remembers the limits in a message, and says whether there were any new ones. In "add a vada under 100" the
        limit is about the vada, not the order."""
        before = self.model_copy()
        if not only_this_dish:
            self.max_total = said.max_total or self.max_total
            self.max_each = said.max_each or self.max_each
        self.max_eta = said.max_eta or self.max_eta
        if said.min_spice or (said.max_spice is not None and said.max_spice <= 1):
            self.max_spice = said.max_spice
        wanted = {*said.dish_words, said.cuisine}
        still = {thing for thing in self.without if not wanted & {thing, *thing.split()}}
        self.without = sorted(still | said.without | said.without_cuisines)
        self.diet = strictest(self.diet, said.diet)
        self.own_diet = strictest(self.own_diet, said.diet if said.diet_is_their_own else None)
        self.avoid = sorted({*self.avoid, *said.avoid})
        self.avoid_other = sorted({*self.avoid_other, *said.avoid_other})
        return self != before

    def start_over(self) -> None:
        """An order is placed. Its limits are over, but an allergy is not, and neither is being Jain."""
        lasting = Memory(diet=self.own_diet, own_diet=self.own_diet, avoid=self.avoid, avoid_other=self.avoid_other)
        for name, value in lasting:
            setattr(self, name, value)

    def finish_wish(self, said: Reading, is_answer: bool) -> Reading:
        """Joins the answer to a question with the request it was asked about: "something spicy" + "Chinese". After a
        search that found nothing, a new limit goes on too: "a dosa within 15 minutes" + "25 minutes is fine"."""
        wish, self.wish = self.wish, {}
        if said.wants_cart or said.wants_tracking or said.wants_cancel or said.asks_if_ordered:
            return said  # "where is my order?" answers nothing we asked
        joined = tuple(dict.fromkeys([*said.dish_words, *wish.get("dish_words", ())]))
        is_new = re.search(r"\b(?:other|another|else|different|aur|naya)\b", said.text)  # "some other chicken dish"
        if said.dish_words and set(said.dish_words) <= KINDS and is_a_dish(joined) and not is_new:
            said, is_answer = replace(said, dish_words=joined), True  # "biryani", and then "chicken"
        new_number = said.max_total or said.max_each or said.max_eta or said.quantity
        if not is_answer and (said.names_food or not new_number):
            return said
        missing = {n: _from_json(value, getattr(said, n)) for n, value in wish.items() if not getattr(said, n)}
        if said.names_food:  # "biryani", and then "no, chinese food", is not Chinese biryani
            missing = {name: value for name, value in missing.items() if name not in ("cuisine", "dish_words")}
        return replace(said, **missing) if missing else said

    def keep_wish(self, said: Reading) -> None:
        self.wish = {name: _for_json(value) for name in _WISHES if (value := getattr(said, name))}


def _for_json(value: Any) -> Any:
    return sorted(value) if isinstance(value, frozenset) else value


def _from_json(value: Any, empty: Any) -> Any:
    """JSON only has lists, where a reading has a tuple or a frozenset."""
    return type(empty)(value) if isinstance(value, list) else value


_WISHES = (
    *("min_spice", "max_spice", "min_rating", "sort_by", "cuisine", "dish_words"),
    *("quantity", "quantity_is"),
)
