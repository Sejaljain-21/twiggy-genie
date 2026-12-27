"""Reads the hard facts out of a message: limits, allergies, diet, numbers and food words.

A language model reads messages too, but it can miss a word. The limits, the diet and the allergies found here are
enforced by code on every call, so "no peanuts" holds even when the model forgets it.

Each fact is taken out of the message once it is understood, so no number counts twice: "2 dosas under 300 in 30
minutes" has one amount, one price and one time. That makes the order in read() matter.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from twiggy.domain.places import PLACES, City, parse_city
from twiggy.domain.safety import ALLERGEN_WORDS, Allergen, Diet, parse_allergens, singular, strictest
from twiggy.domain.words import (
    DISH_NAMES,
    FILLER,
    HINGLISH,
    INGREDIENTS,
    MENU_WORDS,
    OTHER_FOOD,
    SIZES,
    VAGUE,
    plain,
    with_breaks,
)

QuantityIs = Literal["count", "set", "add", "double"]
"""count: "2 dosas". set: "make it two". add: "one more"."""

SortBy = Literal["rating", "price", "eta"]


@dataclass(frozen=True)
class Reading:
    text: str
    max_total: int | None = None
    max_each: int | None = None
    means_the_total: bool = False
    """ "Add a dosa, and keep the total under 500": the limit is about the whole order and not about the dosa."""
    max_eta: int | None = None
    min_rating: float | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    sort_by: SortBy | None = None
    diet: Diet | None = None
    """Said about a person or the whole order. "Veg" beside a dish is one of the dish words instead."""
    is_introduction: bool = False
    """ "I am vegetarian" or "no meat today", and nothing that is asked for."""
    diet_is_their_own: bool = False
    """ "I am vegetarian", and not "veg food" or "no meat today", so it holds after this order too."""
    avoid: frozenset[Allergen] = frozenset()
    avoid_other: frozenset[str] = frozenset()
    """To be avoided although no menu labels it, such as sesame."""
    unnamed_allergy: bool = False
    """ "I have an allergy", and not to what."""
    without: frozenset[str] = frozenset()
    """Not wanted, but no allergy, so looking at dish names is enough: "no paneer today", "no masala dosa"."""
    without_cuisines: frozenset[str] = frozenset()
    cuisine: str | None = None
    city: City | None = None
    restaurants: tuple[str, ...] = ()
    """The restaurants in this city that were named. More than one means it was not clear which."""
    restaurant_asked: str | None = None
    """A restaurant that was named but does not exist here."""
    quantity: int | None = None
    quantity_is: QuantityIs | None = None
    counts_several: bool = False
    """ "One biryani for 4 people", "2 dosas and 1 idli": the quantity is only one of the counts in it."""
    dish_words: tuple[str, ...] = ()
    not_sold: tuple[str, ...] = ()
    """Food that no menu has, such as pizza."""
    unknown: tuple[str, ...] = ()
    nonveg_wanted: bool = False
    is_vague: bool = False
    you_choose: bool = False
    """ "Surprise me" leaves it to us, so there is nothing to ask."""
    wants_usual: bool = False
    is_browsing: bool = False
    cannot_pass_on: tuple[str, ...] = ()
    """Wishes Twiggy has no way to pass on: a delivery time, a note to the kitchen, an address, a way to pay."""
    wants_cancel: bool = False
    wants_cart: bool = False
    asks_about_food: bool = False
    """ "Is it spicy?" and "does the dosa have nuts?" are questions, not wishes."""
    asks_about_restaurant: bool = False
    wants_tracking: bool = False
    asks_how_long: bool = False
    """ "How long will it take?" is about the cart while there is one, and about the last order after that."""
    asks_if_ordered: bool = False
    order_id: str | None = None
    hinglish: bool = False

    @property
    def names_food(self) -> bool:
        return bool(
            self.dish_words
            or self.not_sold
            or self.cuisine
            or self.restaurants
            or self.restaurant_asked
            or self.nonveg_wanted
        )

    @property
    def says_nothing(self) -> bool:
        """Whether nothing in it was understood."""
        return self == Reading(self.text, unknown=self.unknown, is_vague=self.is_vague, hinglish=self.hinglish)

    @property
    def is_searchable(self) -> bool:
        """Whether a search can use any of it. "Jain food" is enough. "No nuts" only says what to leave out."""
        return bool(
            self.names_food
            or self.min_spice
            or self.max_spice is not None
            or self.max_total
            or self.max_each
            or self.max_eta
            or self.sort_by
            or (self.diet and not self.is_introduction)
            or self.is_browsing
            or self.wants_usual
            or self.you_choose
        )


class _Message:
    def __init__(self, text: str) -> None:
        self.left = text

    def take(self, pattern: str) -> re.Match[str] | None:
        """Finds a pattern and removes it from what is left to read."""
        found = re.search(pattern, self.left)
        if found:
            self.left = f"{self.left[: found.start()]} , {self.left[found.end() :]}"
        return found

    def take_all(self, pattern: str) -> list[re.Match[str]]:
        found = []
        while match := self.take(pattern):
            found.append(match)
        return found

    def words(self) -> list[str]:
        return [word for word in dict.fromkeys(self.left.split()) if word != ","]


def read(text: str, restaurant_names: Sequence[str] = ()) -> Reading:
    order_id = re.search(_ORDER_ID, text)
    without_id = with_breaks(re.sub(_ORDER_ID, " my order ", text))  # an id holds digits
    message = _Message(_say_it_for_each(_no_more_than(re.sub(_HOT, r"\1 spicy", without_id))))
    city = message.take(rf"\b(?:(?:from|in|at|to) )?({_CITY})\b(?: (?:mein|me|se))?")
    cannot = ["kitchen"] if message.take_all(_WITHOUT_ONION) else []
    if re.search(_ALLERGY_LIST, message.left):  # what it names is still avoided in this order
        cannot.append("profile")
    restaurants, restaurant_asked = _restaurants(message, restaurant_names)
    asks_about_food, asked_about = _question(message)
    message.take_all(_NOT_A_DIET)
    # Before any pattern that takes a whole clause, or "I am allergic to nuts, is it open?" would lose the allergy.
    avoid, avoid_other, without, unnamed_allergy = _foods_to_avoid(message, asked_about)
    diet, is_rule = _diet(message)
    cannot += [wish for wish, pattern in _CANNOT_PASS_ON_FIRST.items() if message.take_all(pattern)]
    you_choose = bool(message.take_all(_YOU_CHOOSE))
    asks_about_restaurant = bool((restaurants or restaurant_asked) and message.take_all(_ABOUT_RESTAURANT))
    message.take_all(_NOT_A_COUNT)
    max_eta = _max_eta(message)
    min_rating = _min_rating(message)
    means_the_total = bool(
        message.take_all(r"\b(?:in |the |my )*(?:total|all together|altogether|overall|whole order)\b")
    )
    max_total, max_each = _prices(message)
    without_cuisines = {
        name for name, cuisine in _CUISINES.items() if any(message.take_all(p) for p in _not_wanted(cuisine))
    }
    min_spice, max_spice = _spice(message)
    counts = re.findall(r"(?<![₹\d.])\b\d{1,3}\b", message.left)
    quantity, quantity_is = _quantity(message)
    asks_how_long = bool(message.take_all(_HOW_LONG))
    facts = Reading(
        text=plain(text),
        max_total=max_total,
        max_each=max_each,
        means_the_total=means_the_total and max_total is not None,
        max_eta=max_eta,
        min_rating=min_rating,
        min_spice=min_spice,
        max_spice=max_spice,
        diet=diet,
        avoid=avoid,
        avoid_other=avoid_other,
        unnamed_allergy=unnamed_allergy,
        without=without,
        without_cuisines=frozenset(without_cuisines),
        city=parse_city(city[1]) if city else None,
        restaurants=restaurants,
        restaurant_asked=restaurant_asked,
        quantity=quantity,
        quantity_is=quantity_is,
        counts_several=quantity_is in ("count", "add") and len(counts) > 1,  # "2, no, 3" is one
        wants_cancel=bool(message.take_all(r"\bcancel\b(?: (?:my|the|this|that|it|kar do|karo|kar dijiye|order)\b)*")),
        wants_cart=bool(message.take_all(_CART)),
        asks_about_food=asks_about_food,
        asks_about_restaurant=asks_about_restaurant,
        asks_if_ordered=bool(message.take_all(_IS_IT_ORDERED)),
        wants_tracking=bool(message.take_all(_TRACKING)) or asks_how_long,
        asks_how_long=asks_how_long,
        order_id=f"ORD-{order_id[1].upper()}" if order_id else None,
        you_choose=you_choose,
        wants_usual=bool(message.take_all(r"\b(?:my |the |mera )?usual\b")),
        is_browsing=bool(message.take_all(_BROWSING)),
        sort_by=next((by for by, pattern in _SORTS.items() if message.take_all(pattern)), None),
        cannot_pass_on=tuple(
            dict.fromkeys([*cannot, *(wish for wish, pattern in _CANNOT_PASS_ON.items() if message.take_all(pattern))])
        ),
        cuisine=next((name for name, pattern in _CUISINES.items() if message.take_all(pattern)), None),
        nonveg_wanted=bool(message.take_all(r"\bnonveg\b")),
    )
    words = message.words()
    dish_words = tuple(word for word in words if word in MENU_WORDS)
    not_sold = tuple(word for word in words if word not in MENU_WORDS and {word, singular(word)} & OTHER_FOOD)
    known = MENU_WORDS | VAGUE | FILLER | HINGLISH | {*not_sold}
    facts = replace(
        facts,
        dish_words=() if set(dish_words) <= SIZES else dish_words,  # "something special" names no dish
        not_sold=not_sold,
        unknown=tuple(word for word in words if word not in known and re.search(r"[^\W\d]", word)),
    )
    as_written = {*re.findall(r"[a-z]+", text.lower()), *facts.text.split()}
    return replace(
        facts,
        is_introduction=is_rule and not (facts.names_food or VAGUE & set(words)),
        diet_is_their_own=is_rule and bool(re.search(_ABOUT_ME, facts.text)) and not re.search(_ONCE, facts.text),
        is_vague=facts == Reading(facts.text) and bool(VAGUE & set(words)),
        hinglish=bool(HINGLISH & as_written) or re.search(r"[\u0900-\u097f]", text) is not None,
    )


# ── Restaurants ─────────────────────────────────────────────────────────────
# They come first because their names end in a number: "Dosa Express 2" is not two dosas.

_OUR_NAMES = "biryani|chaat|coastal|desi|dosa|dragon|green|grill|masala|royal|spice|sweet|tadka|tiffin|urban"
_PLACE = "cafe|co|corner|darbar|express|house|hub|junction|kitchen|point|restaurant|dhaba|hotel|bhavan|palace"
_NO_NAME = frozenset(
    """a an the any some same this that there here them it somewhere anywhere nearby near good nice best place
    places restaurant restaurants my our your their usual menu list home office work top highest popular famous
    nearest closest cheapest fastest""".split()
)


def _restaurants(message: _Message, names: Sequence[str]) -> tuple[tuple[str, ...], str | None]:
    if exact := tuple(name for name in names if message.take(rf"\b{re.escape(plain(name))}\b")):
        return exact, None
    for short in dict.fromkeys(_without_number(name) for name in names):
        if message.take(rf"\b{re.escape(short)}\b(?! \d)"):
            return tuple(name for name in names if _without_number(name) == short), None
    if found := message.take(rf"\b(?:{_OUR_NAMES}) (?:{_PLACE})\b(?: \d+)?"):
        return (), found[0]
    # "from Meghana's": the words after "from", up to the first one that cannot be part of a name.
    if found := re.search(r"\bfrom (?!(?:my|our) )((?:[a-z']+ ?){1,4}\d*)", message.left):
        name: list[str] = []
        for word in found[1].split():
            if word in MENU_WORDS | OTHER_FOOD | _AVOIDABLE | FILLER - _NO_NAME or word in (
                "se",
                "ke",
                "ka",
                "ki",
                "mein",
            ):
                break
            name.append(word)
        asked = " ".join(name)
        start = re.sub(rf"^(?:(?:{'|'.join(_NO_NAME)}) )+", "", found[1])  # "the best dessert place"
        if not set(name) <= _NO_NAME and not any(re.match(cuisine, start) for cuisine in _CUISINES.values()):
            message.take(rf"\bfrom {re.escape(asked)}")
            return (), asked.removeprefix("the ")
    return (), None


def _without_number(name: str) -> str:
    return re.sub(r" \d+$", "", plain(name))


# ── Time and money ──────────────────────────────────────────────────────────


def _no_more_than(text: str) -> str:
    """ "Not more than 300" and "300 se zyada nahi" are limits, although "more than 300" is none."""
    no = r"(?:not|no|never|don't|dont|do not|shouldn't|should not|cannot|can't|cant)"
    then = r"(?:(?:want|wanna|like|wish|to|be|go|going|cost|take|spend|spending|pay|paying|afford|wait|have|it) )*"
    text = re.sub(rf"\b(?:{no}|nothing|without) {then}(?:above|over|more than|cross|exceed\w*)\b", "under", text)
    between = r"(?:(?:ka|ki|ke|wait|time|paise|kharcha|hona|kuch) )*"
    after = r"(?: (?:hona|ho|dena|chahiye|kar\w*|sakt\w+|jana|jaye))*"
    return re.sub(
        rf"\b(\d+(?: minutes)?) (?:se )?(?:zyada|upar|cross) {between}(?:nahi|na|mat)\b{after}", r"\1 tak", text
    )


_LATER = (
    r"\b(?:(?:at|by|around|before|after|till) )?\d{1,2}(?: \d\d)? (?:am|pm|baje|o'clock)\b"
    r"|\b(?:at|by) \d{1,2}(?: \d\d)?\b(?! (?:minutes|\d))"
    r"|\b(?:after|in the next) \d+ minutes\b|\b\d+ minutes (?:baad|later)\b|\blater\b|\bbaad mein\b|\btomorrow\b"
    r"|\bnext week\b|\bschedul\w+|\bkal (?:subah|shaam|dopahar|raat|bhejna|ke liye|tak)\b"
)


def _max_eta(message: _Message) -> int | None:
    message.take_all(
        r"\b(?:more than|over|above|at least|give me|wait) \d+ minutes\b|\b\d+ minutes (?:se zyada|ruko)\b"
    )
    found = message.take_all(
        r"(?:\b(?:in|within|under|below|less than|max|maximum|upto|up to|at most|by) )*(?:\b\d+ (?:to|se|or) )?"
        r"\b(\d+) minutes\b(?: (?:mein|me|ke andar|andar|tak|se kam|max|or less)\b)?"
        r"|\b(?:arriv\w+|deliver\w*|reach\w*|come|here) (?:in|within|under) (\d+)\b"
    )
    return min((int(limit[1] or limit[2]) for limit in found), default=None)


def _min_rating(message: _Message) -> float | None:
    found = message.take(
        r"\brat(?:ed|ings?)(?: (?:of|is|above|over|at least|more than|minimum|min))* ([1-5](?:\.\d)?)\b\+?(?: stars?)?"
        r"|\b(?:(?:above|over|at least|minimum) )?([1-5](?:\.\d)?) ?\+? ?(?:stars?|rat(?:ed|ing))\b(?: (?:and|or) \w+)?"
        r"|(?<![\d₹])([1-5](?:\.\d)?)\+"
    )
    return float(found[1] or found[2] or found[3]) if found else None


_AT_MOST = (
    "under|below|within|less than|cheaper than|max|maximum|upto|up to|at most|not more than|no more than|budget|limit"
    "|around|about|approx|roughly|spend|in|at|for|is|of|ka|hai"
)
_EACH = (
    r"\b(?:each|apiece|per (?:plate|person|head|portion|dish|piece|item)|a (?:plate|piece|head)|1 (?:ka|ki)|har 1)\b"
)


def _prices(message: _Message) -> tuple[int | None, int | None]:
    """A price in a request is a limit: "under ₹300", "₹300 ke andar", "between 200 and 300", "a dosa for 200". The
    second number is for one portion: "under 200 each"."""
    message.take_all(
        r"\b(?:above|over|more than|at least|minimum|min|starting) ₹?\d+\b"
        r"|₹?\b\d+ (?:se )?(?:zyada|upar|or more|and above)\b"
    )
    each = message.take_all(rf"(?:\b(?:{_AT_MOST}) )*₹?\b(\d{{2,6}})(?: or less| max)? {_EACH}")
    found = [
        *message.take_all(r"(?:\bbetween )?₹?\b\d{2,6} (?:to|and|se|or) ₹?(\d{2,6})\b(?: (?:ke beech|tak|mein|me))?"),
        *message.take_all(rf"(?:\b(?:{_AT_MOST})(?: of)? )+₹?(\d{{2,6}})\b(?! {_PEOPLE}\b)"),
        *message.take_all(
            r"₹?\b(\d{2,6}) (?:ke andar|andar|tak|se kam|(?:ke|se) nee?che|or less|max|budget|mein|me|k[ai]|wal[ai])\b"
        ),
        *message.take_all(r"₹(\d{1,6})\b"),
        *message.take_all(r"\b(\d{3,6})\b"),  # nobody orders 250 dosas
    ]
    limits = [int(price[1]) for price in found if "₹" in price[0] or int(price[1]) >= 30]
    limit = min(limits, default=None)
    if each:
        return limit, min(int(price[1]) for price in each)
    return (None, limit) if message.take_all(_EACH) else (limit, None)


# ── Diet and allergies ──────────────────────────────────────────────────────

_NO_MENU_SAYS = frozenset(
    """coconut sesame til mustard mushroom tomato corn ginger capsicum brinjal beef pork coriander dhania celery
    lentil chickpea kiwi banana mango strawberry honey vinegar""".split()
)
_AVOIDABLE = {form for word in ALLERGEN_WORDS | _NO_MENU_SAYS for form in (word, f"{word}s", f"{word}es")}
_FOOD = rf"(?:{'|'.join(sorted(_AVOIDABLE, key=len, reverse=True))})"
_AND = r"(?: (?:,|and|or|aur|ya|no|nor|also))+ "
_FOODS = rf"{_FOOD}(?:{_AND}{_FOOD})*"
_DISH = rf"(?:{'|'.join(sorted(MENU_WORDS - SIZES - {'veg'}))})"
_ONLY_A_DISH = rf"(?:{'|'.join(sorted(MENU_WORDS - SIZES - _AVOIDABLE - {'veg'}))})"
_DISH_NAME = rf"(?:{'|'.join(sorted(DISH_NAMES, key=len, reverse=True))})"
_JUST_A_DISH = frozenset({"paneer", "butter", "prawn", "crab", "rava"})
"""These are in the dish names. "No paneer today" hides paneer dishes, it does not ban all dairy."""
_NOT_ONLY_DISHES = "|".join(sorted(_AVOIDABLE - _JUST_A_DISH, key=len, reverse=True))

_NEVER = (
    r"(?:(?:do|does|can|could|will) not|(?:do|does|ca|could|wo)n'?t|cannot|never|must not|should not)"
    r" (?:eat|have|want|take|like|tolerate|digest|handle|stand|add|put|include|give|send)(?: me| us)?"
)
_NO = (
    r"(?:(?<!why )not|no|non|zero|without|(?<!ke )bina|avoid|avoiding|skip|minus|except|free of|nothing(?: with)?"
    r"|free from|(?:stay|keep|staying|keeping) away from"
    rf"|(?:any|every)thing but|other than|apart from|(?:tired|sick|bored) of|mood nahi(?: hai)?|{_NEVER})"
)
_NAHI = (
    r"(?: (?:wal[aie]|ka|ki|kuch|bilkul|pasand|allowed))* (?:nahi|mat|na)\b"
    r"(?: (?:kha\w+|chahiye|dalna|dena|hai|hoon|ho)\b)*"
)


def _not_wanted(food: str) -> list[str]:
    return [
        rf"\b{_NO}(?: (?:any|the|added))? ({food})\b",
        rf"\b({food})(?: (?:free|less)\b(?! (?:than|from|of)\b)|{_NAHI}"
        r"| (?:ke (?:alawa|ilawa|siva|bina)|chhod(?: ke| kar)?)\b)",
    ]


_NO_DISH = rf"((?!eggs?\b)(?:{_NOT_ONLY_DISHES}))\b(?! {_DISH}\b)"
TAKES_OUT_AN_INGREDIENT = [  # "remove the egg" means the egg biryani, but no dish is just peanuts
    rf"\b(?:remove|delete|drop|take out|leave out|pick out)(?: (?:all|any|the))* {_NO_DISH}",
    rf"\btake (?:the )?{_NO_DISH} (?:out|off|away)\b|\b{_NO_DISH}(?: ko)? (?:hata|nikal)\w*",
]
_ILL = (
    r"(?:allerg\w+|anaphyla\w+|intoleran\w+|problems?|issues?|rash(?:es)?|hives|sick(?! of)|swell\w*"
    r"|react(?:s|ions?)?|dikkat|takleef|bimar)"
)
_MAKES_ILL = [
    rf"\b{_ILL}(?: (?:badly|to|with|from|by|of|after|if|i|eat|eating|have|having|hai|is|are|all|any|towards))*"
    rf" ({_FOODS})\b(?! {_DISH}\b)",
    rf"\b({_FOODS})(?: (?:se|ki|ka|ke|mujhe|makes?|gives?|causes?|me|us|him|her|my|a|bad))* {_ILL}(?: hai)?",
    rf"\b({_FOODS})(?: mujhe)? (?:(?:(?:do|does) not|(?:do|does)n'?t) (?:suit|agree)|suits? nahi)\b"
    r"(?: (?:with|me|us|him|her|karta|karti|karte|hota|hoti))*",
    rf"\b({_FOODS}) (?:makes?|made|gives?|gave) (?:[a-z]+ ){{1,4}}{_ILL}",
    rf"\b({_FOODS})(?: (?:will|can|could|would|might))? kills? (?:me|us|him|her|them)\b",
    # "Isme egg hoga na, mummy nahi khati"
    rf"\b({_FOODS})\b(?! {_DISH}\b)[^,]* , [^,]*\b(?:nahi kha\w+|(?:do|does)(?: not|n'?t) eat)"
    r"(?: (?:it|that|this|them))?(?= ,|$)",
]
_NOT_ALLERGIC = (  # these sound like rules and are none: "not allergic to nuts", "koi allergy nahi"
    rf"\b(?:not|isn't|aren't|never) allergic to (?:any )?(?:{_FOODS}|\w+)|\ballergic to (?:nothing|none)\b"
    rf"|\b(?:no|koi|any)(?: known)?(?: food| {_FOOD})? {_ILL}(?: (?:with|to|from)(?: any)? {_FOODS})?"
    r"(?: nahi)?(?: hai)?"
    rf"|\b{_FOODS} (?:is|are) not (?:a |an )?(?:problem|issue)\b|\b(?:do not|don'?t) mind (?:any )?{_FOODS}\b"
)
_AN_ALLERGY = r"\ballerg(?:ic|y|ies)\b(?: (?:is|are)(?: (?:only|just|very|really|quite))* mild\b)?"  # no mild food
_ANY_NO = (
    r"\b(?:no|not|nothing|nahi|mat|never|cannot|can'?t|don'?t|doesn'?t|won'?t|isn'?t|avoid|allowed|bad|hata\w*|nikal\w*"
    rf"|{_ILL})\b"
)
_LOOSE_FOOD = rf"(?<!\beat )(?<!\bextra )(?<!\bmore )\b({_NOT_ONLY_DISHES})\b(?! {_DISH}\b)"
_NO_FOOD = (
    "everything|many|several|lots|severe|bad|serious|mild|strong|food|skin|not|sure|yes|yeah|ok|okay|no|idea|maybe"
    "|dont|don't|know|remember|forgot|what|this|that|the|cancel|show|track|where|leave|forget|skip"
)
_INGREDIENT = rf"(?:{'|'.join(sorted(INGREDIENTS - _AVOIDABLE - {'veg'}))})"
_NO_THING = "cured|gone|better|over|" + "|".join(
    sorted(VAGUE | FILLER | HINGLISH | (MENU_WORDS | OTHER_FOOD) - INGREDIENTS - _AVOIDABLE)
)
_THING = rf"(?!(?:{_NO_THING}|{_NO_FOOD})\b)[a-z]+"
_IS_ALLERGIC_TO = r"(?:allerg\w+|anaphyla\w+|intoleran\w+) (?:to|is|are)"
_THEN = rf"\b(?! {_ONLY_A_DISH}\b)"
_LABELLED = rf"(?:{_FOOD}|onion|garlic)"
_LISTED = rf"(?:{_LABELLED}|{_INGREDIENT})"
_ALLERGIC_TO = [  # no menu may label it, but then the preview says that only the dish names were checked
    rf"\b{_IS_ALLERGIC_TO} (?:({_FOOD})\b|({_THING}){_THEN})",
    rf"\b({_THING}) (?:se|ki|ka) allerg\w+|\b({_INGREDIENT}) (?:se|ki|ka) {_ILL}\b",
    rf"\b({_LISTED}) allerg(?:y|ies)\b|\b(?:a|an|my|have|has|got) ({_THING}) allerg(?:y|ies)\b",
]

_OR = r"(?:or|nor|ya)"
_SAID_ONCE = [
    # "no chicken or mutton", "without onion and peanuts", "I am allergic to garlic and peanuts"
    rf"\b({_NO}(?: any)?) ({_LISTED}) {_OR} (?={_LISTED}{_THEN})",
    rf"\b({_NO}(?: any)?) ({_LABELLED})(?: (?:,|and|aur))+ (?={_LABELLED}{_THEN})",
    rf"\b({_NO}|{_IS_ALLERGIC_TO}) ({_NOT_ONLY_DISHES}) (?=(?:{_NOT_ONLY_DISHES}){_THEN})",  # "no egg dairy or nuts"
    rf"\b({_IS_ALLERGIC_TO}) ({_LISTED}|{_THING})(?: (?:,|and|or|aur|ya))+ (?={_LISTED}{_THEN})",
    rf"\b({_IS_ALLERGIC_TO}) ({_LISTED}|{_THING}) (?:and|or) (?={_THING}(?: (?:,|and|or|please|too)(?: |$)|$))",
]
_BUT_ALLERGIC_TO = (  # "not allergic to nuts but to eggs", "no allergies, just peanuts"
    rf"\bnot allergic to (?:any )?{_FOODS}(?: ,)? but(?: allergic)? to "
    r"|\b(?:no|koi)(?: known)?(?: food)? allerg(?:y|ies)(?: ,)?"
    rf" (?:just|only|except|but|other than|apart from)(?: (?:to|for))? (?=(?:{_NOT_ONLY_DISHES}){_THEN})"
)


def spread_no(text: str) -> str:
    """ "Something that isn't dosa, idli or anything south indian" becomes "no dosa , no idli , no south indian".

    After a plain "no", a comma may start the wish itself ("no dosa, idli or vada please"), so there only "or anything"
    ends a longer list.
    """
    cuisine = "|".join(_CUISINES.values())
    kind = rf"(?:{cuisine}|\b(?:{_DISH_NAME}|{_DISH}|{_FOOD})\b)"
    last = rf"(?: ,)? {_OR}(?: (?:any|anything))? {kind}"
    for no_to_all in (
        rf"\b(?:that|which)(?:(?: is|'s|s)? not| isn'?t)(?: (?:any|anything))? ({kind}(?:(?: , {kind})*{last})?)",
        rf"\b{_NO}(?: any)? ({kind} {_OR}(?: (?:any|anything))? (?:{cuisine}))",
        rf"\b{_NO}(?: any)? ({kind}(?: , {kind})+(?: ,)? {_OR} anything (?:{cuisine}))",
    ):
        text = re.sub(no_to_all, lambda m: " , ".join(f"no {food}" for food in re.findall(kind, m[1])), text)
    return text


def _say_it_for_each(text: str) -> str:
    """ "No chicken or mutton" becomes "no chicken , no mutton". Every pattern below then reads one food at a time."""
    text = re.sub(_BUT_ALLERGIC_TO, " , allergic to ", text)
    text = re.sub(rf"\b({_LISTED}) (?:and|or|aur|ya) (?={_LISTED} (?:allerg|se allerg))", r"\1 allergy , ", text)
    cuisine = "|".join(_CUISINES.values())
    text = spread_no(text)
    before = ""
    while text != before:
        before = text
        for once in _SAID_ONCE:
            text = re.sub(once, r"\1 \2 , \1 ", text)
        text = re.sub(rf"\b({_NO}) ({cuisine}) (?:and|or|aur|ya) (?={cuisine})", r"\1 \2 , \1 ", text)
    return text


_PROPERTY = rf"({_FOODS}|spicy|teekha|hot|mild|veg|vegetarian|nonveg|vegan|jain)(?! (?:free|less|nahi|mat|na)\b)"
_IT = (
    r"(?:it|this|that|these|those|they|everything|(?:the|my|this|that)(?: (?!no\b|not\b|without\b|bina\b)[a-z]+){1,5}?)"
)
_ABOUT_FOOD = (
    rf"\b(?:is|are|does|do|will) {_IT}"
    r"(?: (?:be|have|has|contain|contains|any|some|very|too|really|pure|made|with|of|in))*"
    rf" {_PROPERTY}\b|\b{_PROPERTY} (?:hai|hain) (?:kya|na)\b"
    rf"|\b(?:kya yeh|isme|ismein|usme) (?:kuch )?{_PROPERTY} hai\b"
    rf"|\b(?:is|are) there (?:any |some )?{_PROPERTY} in (?:it|this|that|them|these)\b"
    r"|\bhow (spicy|hot) (?:is|are)\b|\bkitn[ai] (teekha)\b|\bwhat (?:does|do) (?:it|they|this|that) (?:have|contain)\b"
    r"|\bwhat(?:'s|s| is) in (?:it|this|that|them|these|the)\b|\bisme(?:in)? kya(?: kya)? hai\b|\ballergens?\b"
)


def _question(message: _Message) -> tuple[bool, str]:
    """Whether it asks what the food is like, and the word it asks about. That word is taken out: "is it spicy?" is no
    wish for something spicy, and "is it veg?" no diet."""
    text = re.sub(r" (?:at|from) +, +", " ", message.left)  # the restaurant in "does the salad at X have nuts"
    found = re.search(_ABOUT_FOOD, text)
    if not found or not found.lastindex:
        return found is not None, ""
    start, end = found.span(found.lastindex)
    message.left = f"{text[:start]} , {text[end:]}"
    return True, found[found.lastindex]


def _foods_to_avoid(
    message: _Message, asked_about: str
) -> tuple[frozenset[Allergen], frozenset[str], frozenset[str], bool]:
    """What menus label, what they do not, dishes that are just not wanted, and whether an allergy has no name yet."""
    message.take_all(_NOT_ALLERGIC)
    ill = [found for pattern in (*_MAKES_ILL, *_ALLERGIC_TO) for found in message.take_all(pattern)]
    allergies = [next(filter(None, found.groups())) for found in ill]
    allergic = [food for foods in allergies for food in _split(foods)]
    is_taste = not re.search(r"\ballerg(?:ic|y|ies)\b", message.left)  # "no prawns, I am allergic" is more than that
    without = (
        {f[1] for pattern in _not_wanted(_DISH_NAME) for f in message.take_all(pattern)} if is_taste else set[str]()
    )
    no_food = [found for p in (*_not_wanted(_FOODS), *TAKES_OUT_AN_INGREDIENT) for found in message.take_all(p)]
    unwanted = {food for found in no_food for foods in found.groups() if foods for food in _split(foods)}
    unwanted |= set(_beside_a_no(message))
    unnamed = bool(message.take_all(_AN_ALLERGY)) and not (allergic or unwanted)
    if unnamed:  # "Does it have nuts? I am allergic." The egg in "egg fried rice, I am allergic" is only a dish.
        loose = message.take_all(rf"\b({_FOODS})\b(?! {_DISH}\b)")
        allergic = [food for words in (asked_about, *(found[1] for found in loose)) for food in _split(words)]
        allergic = [food for food in allergic if re.fullmatch(_FOOD, food)]
        unnamed = not allergic
    without |= unwanted & _JUST_A_DISH if is_taste else set()
    without |= {found[1] for pattern in _not_wanted(_DISH) for found in message.take_all(pattern)}
    rules = parse_allergens([*allergic, *(unwanted - without)])
    avoid = set(rules.known)
    if re.search(r"\bvegan\b", message.left):
        avoid |= {"dairy", "egg"}
    if message.take_all(r"\beggless\b"):
        avoid.add("egg")
    if message.take_all(r"\bco?eliac\b"):
        avoid.add("gluten")
    return frozenset(avoid), rules.other, frozenset(without), unnamed


def _beside_a_no(message: _Message) -> list[str]:
    """The net under all patterns above: an allergen in one clause with any kind of no is left out. "My son can't do
    dairy", "bete ko peanuts allowed nahi hai". At worst a dish too many is left out, and the reply says so."""
    found: list[str] = []
    clauses = message.left.split(",")
    for number, clause in enumerate(clauses):
        if re.search(_ANY_NO, clause):
            found += re.findall(_LOOSE_FOOD, clause)
            clauses[number] = re.sub(_LOOSE_FOOD, " ", clause)
    message.left = ",".join(clauses)
    return found


def _split(foods: str) -> list[str]:
    return re.split(_AND, foods)


_NOT_A_DIET = (
    r"\b(?:not|isn't|aren't|no longer|not even) (?:a )?(?:veg|vegetarian|vegan|jain|eggetarian)\b"
    r"|\b(?:veg|vegetarian) nahi\b"
)
_ONION = r"(?:onion|garlic)(?:(?: (?:,|and|or|no|aur|ya))* (?:onion|garlic))*"
_NO_ONION = rf"\b{_NO} {_ONION}\b(?: ke)?|\b{_ONION}(?: free\b|{_NAHI})"
_NO_MEAT = rf"\b{_NO}(?: any)? (?:meat|nonveg)\b|\b(?:meat|nonveg)(?: ?(?:free|less)\b|{_NAHI})"
_EATS_EGG = r"\b(?:eat|have|only) egg\b|\begg (?:is |are )?(?:ok|okay|fine|allowed|chalega|kha\w+)\b"
_WHO = (
    r"(?:i am|i'm|im|main|hum|we are|we're|they are|(?:he|she) is|of us (?:is|are)"
    r"|(?:wife|husband|mother|father|mom|mum|dad|friend|son|daughter|brother|sister|kid|guest) is"
    r"|(?:friends|parents|kids|guests) are)(?: (?:a|all|both|also|pure|strict|strictly))*"
)

_ABOUT_ME = r"\b(?:i|i'm|im|main|hum|we|we're)\b"
_ONCE = r"\b(?:today|tonight|aaj|now|this time)\b"


def _diet(message: _Message) -> tuple[Diet | None, bool]:
    """The strictest diet that was named, and whether it was a rule or about a person: "no meat", "I am Jain"."""
    diets: set[Diet] = set()
    is_rule = re.search(rf"\b{_WHO} (?:veg|vegetarian|vegan|eggetarian|jain)\b", message.left) is not None
    if message.take_all(_NO_ONION):  # Jain food has neither
        diets.add("jain")
        is_rule = True
    if message.take_all(_NO_MEAT):
        diets.add("eggetarian" if message.take_all(_EATS_EGG) else "veg")
        is_rule = True
    if message.take_all(r"\bjain\b"):
        diets.add("jain")
    if message.take_all(r"\beggetarian\b"):
        diets.add("eggetarian")
    if message.take_all(r"\bvegan\b"):
        diets.add("veg")
    message.take_all(rf"\b{_WHO} nonveg\b(?: (?:hoon|hain|hai))?")

    # "I'm veg" and "only veg" are about the person. A plain "veg" is about the whole order, unless a dish is named:
    # then it is a word of that dish, as in "veg biryani" or "one veg and one chicken biryani".
    about_me = rf"\b(?:{_WHO}|(?:pure|only|sirf|strictly)) (?:veg|vegetarian)\b(?! {_DISH}\b)"
    if message.take_all(rf"{about_me}|\b(?:veg|vegetarian) (?:only|hi)\b"):
        diets.add("veg")
    if re.search(rf"\b{_DISH}\b", message.left):
        message.left = re.sub(r"\bvegetarian\b", "veg", message.left)
    elif message.take_all(r"\b(?:veg|vegetarian)\b"):
        diets.add("veg")
    return strictest(*diets), is_rule


# ── How many ────────────────────────────────────────────────────────────────

_NOT_A_COUNT = (  # "flat 12, sector 45", "200 gm"
    r"\b(?:flat|floor|sector|house|block|room|gate|tower|wing|plot|road|lane|phase|pin|pincode|phone|top) \d+\b"
    r"|\b\d+(?:\.\d+)? ?(?:g|gms?|grams?|ml|kgs?|lit(?:re|er)s?|kms?)\b"
)
_PEOPLE = r"(?:people|persons|log|logon|of us|friends|guests|adults)"
_COMPANY = (
    r"(?:friends|others|dost|kids|sons|daughters|brothers|sisters|colleagues|cousins|roommates|guests|bete|betiyan)"
)


def _quantity(message: _Message) -> tuple[int | None, QuantityIs | None]:
    if message.take_all(r"\b(?:double|dugna)\b(?: (?:it|this|that|the order|everything|kar do)\b)?"):
        return 2, "double"
    if friends := message.take(rf"\b(?:me|i|main|mere|us) (?:and|aur|plus|with) (?:my )?(\d+) {_COMPANY}\b"):
        return int(friends[1]) + 1, "count"
    message.take_all(r"\b\d+ (?:less|fewer|kam)\b(?: kar do)?")  # "one less" is an edit, and not one of anything
    message.take_all(r"\b(?:son|daughter|kid|child|baby|boy|girl|he|she|who) is \d+\b|\b\d+ years?(?: old)?\b")
    exactly = message.take(
        r"\b\d+ (?:nahi|no|not|sorry|oops|actually|i mean) (\d+)\b"
        r"|\b(?:make|change|set)(?: (?:it|that|them|this|quantity))*(?: to)? (\d+)\b(?! of)"
        r"|\b(\d+) (?:kar do|kar dijiye|kar dena|karo|rakho)\b|\bactually (\d+)\b|\b(?:just|only|sirf|bas) (\d+|one)$"
        r"|\bmake\b.* (\d+)$"  # "make the masala dosa two"
        r"|\bmake (?:it|that|them) (to|too)$"  # what a microphone hears for "make it two"
    )
    if exactly:
        number = next(group for group in exactly.groups() if group)
        if exactly[6]:  # give the dish back, only the number is used up
            message.left = f"{message.left} {exactly[0].removesuffix(number)}"
        return {"to": 2, "too": 2, "one": 1}.get(number) or int(number), "set"
    if more := message.take(r"\b(\d+) (?:more|aur|extra)\b|\b(?:aur|another|extra) (\d+)\b|\banother\b"):
        return int(more[1] or more[2] or 1), "add"

    adds = message.take_all(r"\b(?:add|also|bhi|dalna|jodo|jod do)\b|\b(?:more|aur)$")
    people = message.take(rf"\bfor (\d+)\b(?: {_PEOPLE})?(?! minutes)|\b(\d+) {_PEOPLE}\b(?: ke liye)?")
    number = message.take(r"(?<![₹\d.])\b(\d{1,3})\b(?! minutes|\.\d)(?: ?x\b| (?:plates?|portions?|pieces?)\b)?")
    counted = int(people[1] or people[2]) if people else int(number[1]) if number else None
    if adds and (number or set(message.words()) & (MENU_WORDS | OTHER_FOOD)):
        return counted or 1, "add"
    return (counted, "count") if counted else (None, None)


# ── Taste, order, cuisine ───────────────────────────────────────────────────

_SPICY = r"(?:spicy|spice|spices|teekha|mirchi?)"
_HOT = r"\b(really|very|extra|super|too) hot\b"  # a "hot dosa" is just not cold
_NOT_SPICY = {
    2: rf"\b(?:{_NO}|less|kam|medium) (?:(?:too|very|so|that|much|zyada) )+{_SPICY}\b"
    rf"|\b(?:less|kam|medium|low) (?:{_SPICY}|masala)\b|\b(?:{_SPICY}|masala) kam\b(?: (?:ho|rakhna|karna|karo))?"
    rf"|\bmilder\b|\bzyada {_SPICY} (?:nahi|na ho|mat)\b",
    1: rf"\b(?:{_NO}|non|zero|isn'?t|barely|hardly)"
    rf"(?: (?:the|at all|any|anything|something|even|a (?:bit|little)))* {_SPICY}\b"
    rf"|\b{_SPICY}(?: (?:food|khana))?(?: se)? {_ILL}(?: hai)?|\b{_SPICY}(?: free\b|{_NAHI})|\bmild\b",
}


def _spice(message: _Message) -> tuple[int | None, int | None]:
    """The menus rate spice from 0 to 5."""
    if level := message.take(r"\bspice level ((?:[a-z]+ )*)([0-5])\b"):
        at_least = re.search(r"\b(?:least|above|over|min|minimum|more)\b", level[1])
        return (int(level[2]), None) if at_least else (None, int(level[2]))
    for most, pattern in _NOT_SPICY.items():
        if message.take_all(pattern):
            return None, most
    if message.take_all(rf"\b(?:little|bit|slightly|thoda|halka) {_SPICY}\b"):
        return 1, 2
    if message.take_all(rf"\b(?:very|extra|super|really|bahut|zyada|ekdum|full|extremely) {_SPICY}\b"):
        return 4, None
    return (3, None) if message.take_all(rf"\b(?:{_SPICY}|spicier|hotter)\b") else (None, None)


_SORTS: dict[SortBy, str] = {
    "price": r"\b(?:sabse )?sast[aei]\b|\bcheap(?:er|est)?\b"
    r"|\b(?:less expensive|affordable|budget friendly|lowest price)\b",
    "eta": r"\b(?:fast(?:er|est)|quick(?:er|est|ly)?|asap|urgently?)\b|\bfast\b(?! food)|\b(?:sabse )?jaldi(?: se)?\b",
    "rating": r"\b(?:top|highest|best|high) rated\b|\bbest\b|\bsabse accha\b|\bpopular\b|\bfamous\b",
}
_CUISINES = {
    "South Indian": r"\bsouth indian\b",
    "North Indian": r"\bnorth indian\b|\bpunjabi\b|\bmughlai\b",
    "Chinese": r"\b(?:indo )?chinese\b",
    "Street Food": r"\bstreet ?food\b|(?<!sprouts )\bchaats?\b",
    "Healthy": r"\bhealthy\b|\bdiet food\b|\blow cal\w*\b",
    "Seafood": r"\bsea ?food\b",
    "Desserts": r"\bdesserts?\b|\bsweets?(?: dish(?:es)?)?\b|\bmeetha\b|\bmithai\b",
}
"""Biryani is a cuisine too, but the word is in the dish names, so it is read as a dish."""

_BROWSING = (
    r"\b(?:show|dikhao|dikha do)\b(?: me| us)?|^list\b|\bmenu\b|\boptions\b|\bany (?:suggestions|ideas)\b"
    r"|\bwhat (?:do you (?:have|recommend|suggest)|can i (?:get|have|eat)|is there|all|are (?:the|my|some))\b"
    r"|\bwhat(?:'s| is) (?:good|available|there|on the menu|nice|popular)\b|(?<!they )\b(?:recommend|suggest)\b"
    r"|\bkya (?:kya )?(?:milega|milta|hai|mil sakta)\b|\b(?:do you have|is there|are there|have you got)\b"
)
_CART = (
    r"\b(?:show|see|view|check|open|what(?:'s|s| is| do i have)(?: there)? in)(?: me)?(?: (?:my|the|mera))?"
    r" (?:cart|basket)\b|\b(?:cart|basket) (?:dikhao|dikha do|mein kya(?: kya)? hai)\b"
    r"|^(?:my |the )?(?:cart|basket)$|\bcheck ?out\b|\bwhat(?:'s|s| is) (?:the|my) (?:total|bill)\b"
    r"|\btotal (?:kitna|kya|batao)\b|\bkitn[ae] (?:hua|ka hai|paise)\b"
    r"|\bhow much (?:is (?:it|that|this|everything)|in total|(?:will|does) (?:it|that|this) (?:cost|come to))\b"
)
_ABOUT_RESTAURANT = (  # its name was taken out already, and left a comma
    r"\bhow (?:far|good|long|much time)\b[^,]*(?:, [^,]*)?|\brating of\b|\bwhat [^\d]*\brating\b"
    r"|\bis\b(?:(?!\bis\b)[^\d])*?\b(?:open|closed|good)\b"
    r"|\bwhen\b[^\d]*?\b(?:open|close)s?\b|\b(?:description|timings?|reviews?)\b|\btell me (?:more )?about\b"
    r"|\bkitni door\b|\b(?:khula|band) hai\b"
)
_ORDER_ID = r"(?i)\bord[ -]?([0-9a-z]{8})\b"
_HOW_LONG = (
    r"\bhow (?:long|much time)(?: (?:will|does|would|is) (?:it|this|that|the food|delivery)"
    r"(?: (?:take|be|going|to|come|arrive|reach))*|$)|\bkitn[ai] (?:time|der)\b|\bkab (?:tak )?aa?yega\b"
)
_TRACKING = (
    r"\bwhere(?: is|'s|s) (?:my|the) (?:order|food)\b|\btrack\b(?: (?:my|the) order\b)?|\border status\b"
    r"|\bstatus of (?:my|the) order\b|\bhow long\b.*\border\b|\border (?:kahan|kaha|kidhar|kab)\b(?: hai\b)?"
    r"|\bwhat (?:is|was) my (?:last|latest|previous) order\b"
    r"|\bwhat did i (?:last )?(?:order|eat|have)\b(?: last time| last week| last| yesterday)?"
    r"|\bwhere(?:'s| is) (?:it|my)\b"
    r"|\b(?:when|why)\b.*\b(?:come|coming|arriv\w*|reach\w*|here|late|delayed)\b(?: yet)?"
    r"|\b(?:is|has|did) (?:it|my [a-z ]+) (?:left|coming|arrived?|late|on (?:the|its) way|out for delivery)\b"
    r"|\b(?:abhi tak )?(?:nahi aa?ya|aa?ya nahi)\b|\bkahan (?:hai|tak)\b"
)
_IS_IT_ORDERED = (
    r"\b(?:did|have) you (?:already )?(?:order|place|book|confirm)\w*\b(?: (?:it|this|my|the|order|already|yet))*"
    r"|\b(?:is|has|was) (?:it|this|that|(?:my|the) order)(?: been)?(?: already)? (?:ordered|placed|booked|confirmed)\b"
    r"(?: yet| already)?|\border (?:ho gay?a|ho chuka|hua)\b(?: hai\b| kya\b)*"
)
_YOU_CHOOSE = (
    r"\bsurprise me\b|\byou (?:pick|choose|decide)\b|\byour choice\b|\bwhatever you \w+\b"
    r"|\bwhatever(?:'s| is) (?:good|nice|best|popular|available)\b"
    r"|\bkuch bhi\b(?: khila\w*| do)*"
    r"|\b(?:aap|tum) (?:hi )?(?:batao|bata do|chuno|dekh lo)\b"
)
_CITY = "|".join(sorted((name for info in PLACES.values() for name in info.aliases), key=len, reverse=True))
_ALLERGY_LIST = r"\b(?:to|from|in|on|update|change|edit) my allerg(?:y|ies)\b"
_WITHOUT_ONION = r"\b(?:make|cook|prepare) (?:it|this|that|them) (?:without|with no) (?:onion|garlic)\b"
"""A note for the kitchen, and read before the diet, because "no onion" is Jain food."""

_CANNOT_PASS_ON_FIRST = {
    "profile": r"\b(?:change|update|set|edit|switch|make)(?: (?:the|diet|budget|address|city|name|in|on))* my"
    r"(?: [a-z]+)? (?:diet|budget|address|city|location|name|profile|password)\b(?: (?:to|as|is)(?: ₹?[\w']+){1,3})?",
    "time": _LATER,
    "fee": r"(?:\b(?:is|are) there (?:an?|any) |\b(?:how much|what) is the )?"
    r"\b(?:delivery|platform|packing|packaging|extra|hidden|service) (?:fee|charge|cost)s?\b"
    r"|\bfree delivery\b|\bgst\b|\btax(?:es)?\b",
}
"""These are read before the prices and times, because they hold numbers that are none of those."""
_CANNOT_PASS_ON = {
    "kitchen": r"\b(?:less|no|extra|more|kam|zyada) (?:oil|salt|sugar|msg|ice|cheese|gravy|butter|raita|chutney|sauce"
    r"|namak|tel)\b|\bcutlery\b|\bwell done\b|\btell the (?:chef|kitchen|restaurant)\b|\bon the side\b",
    "address": r"\b(?:deliver|send|bring|drop)(?: it| this)? (?:to|at) (?:(?:my|the|our) )?[a-z]+\b"
    r"|\bto (?:my|the) (?:office|home|hostel)\b|\bat the (?:gate|door|reception)\b"
    r"|\b(?:office|ghar) (?:pe|par|mein) (?:bhej|manga)\w*\b",
    "payment": r"\bcash(?: on delivery)?\b|\bcod\b|\bupi\b|\bcoupons?\b|\bpromo(?: codes?)?\b|\bdiscounts?\b"
    r"|\bpay (?:by|with|using)(?: \w+)?\b",
}
