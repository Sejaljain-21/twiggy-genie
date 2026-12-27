"""The planner without a language model.

It covers ordinary requests well enough to order food when no API key is set, when a provider is down, or when the
daily budget for models is used up. It is also what makes the behaviour of a turn testable word for word.
"""

import re
from collections import Counter
from dataclasses import replace
from typing import Any

from twiggy.domain.reading import Reading, read, spread_no
from twiggy.domain.safety import allergen_label
from twiggy.domain.words import DISH_NAMES, KINDS, OTHER_FOOD, base_name, names_of, plain, with_breaks
from twiggy.genie import lines
from twiggy.genie.edits import edit_cart, parse_edit
from twiggy.genie.shop import Result
from twiggy.genie.turn import Turn
from twiggy.genie.views import PlannerView

Dish = dict[str, Any]

_SMALL_TALK = [
    (
        re.compile(
            r"(?:hi+|hello+|hey+|namaste|namaskar|good (?:morning|afternoon|evening)|how are you|kaise ho)"
            r"(?: genie| there| how are you| kaise ho)*"
        ),
        lines.HELLO,
    ),
    (
        re.compile(
            r"(?:(?:ok|okay|great|nice) )?(?:thanks|thank you|thank u|shukriya|dhanyavaad|bye|good night|alvida)"
            r"(?: so much| very much| genie| a lot| bhai| yaar| ji| bye)*"
        ),
        lines.WELCOME,
    ),
    (re.compile(r"(?:a+w+ )?(?:(?:so|very|how|that is|that's|thats) )*(?:sweet|kind|nice) of you"), lines.WELCOME),
    (re.compile(r"help|who are you|what can you do|(?:tum |aap )?kaun ho|kya kar sakte ho"), lines.WHAT_I_DO),
    (re.compile(r"h+m+|nice|great|good|cool|perfect|awesome|wow|alright|accha"), lines.OKAY),
]
_AGAIN = re.compile(r"\b(?:same as (?:last|yesterday)|last order|reorder|repeat|wahi)\b|\border\b.*\bagain\b")
_SECOND_THOUGHT = re.compile(r"\b(?:sorry|oops|i mean|actually no|no wait|wait no|no no|nahi nahi)\b[ ,]*")
_NOT_ON_MENUS = re.compile(
    r"\b(?:halal|jhatka|calorie\w*|protein|carbs?|nutrition\w*|ingredients?|serves?|portion size|how big|gram|grams"
    r"|sugar|cheeni|diabet\w+|keto|organic|feeds?|how many (?:people|persons)|kitne log)\b"
    rf"|\b(?:onions?|garlic)\b(?! (?:{'|'.join(sorted(OTHER_FOOD))})s?\b)"  # "garlic naan" is a dish, not a question
)
_INSISTS = re.compile(
    r"\b(?:anyway|anyways|regardless|phir bhi|chalta hai|override|responsibility)\b"
    r"|\b(?:add|order|send|get|put|give me|want) (?:it|that)\b|\b(?:bhej|de|daal|laga|mangwa) (?:do|dijiye)\b"
)
_IS_A_QUESTION = re.compile(r"^(?:how|what|which|is|are|does|do|can|kitn[aei]|kya)\b")
_ASKS = re.compile(  # "is dosa ko hata do" is no question: that "is" is Hindi
    r"^(?:(?:and|so|but|ok|okay|wait) )*(?:is (?:it|this|that|the|there)|are (?:they|these|the)|does|did|was|how|why"
    r"|who|what|whats|what's|which|when|where|kitn[aei]|kyun|kya (?:yeh|isme))\b"
)
_ASKS_FOR_FOOD = re.compile(
    r"\b(?:how|what) about\b|\bwhat else\b|\bcan i\b|\bmilega\b|\bcheap\w+\b|\bbest\b|\bfast\w+\b"
)
_BY_MISTAKE = re.compile(r"\bby mistake\b|\bgalti se\b|\bdid(?: not|n't|nt) (?:want|mean)\b")
_WANTS_MORE = re.compile(r"\b(?:add|also|too|something|anything|aur|bhi|kuch|daal)\b")
_ELSE = re.compile(r"\b(?:else|other|another|different)\b|\bkuch aur\b|\baur (?:kuch|dikha\w*)\b")
_WANTS_SOMETHING = re.compile(r"\b(?:something|anything|kuch)\b")
_NEXT_CHANGE = (
    r"(?:,|\band\b|\baur\b|\bthen\b) ?(?:then |also )?(?=(?:add|remove|make|swap|change|delete|drop|skip|take)\b)"
)
_NEXT_VERB = r" (?=(?:add|remove|delete|swap) )"  # speech has no commas: "remove the vada add an idli"
_NAMES = "|".join(sorted(DISH_NAMES, key=len, reverse=True))
_FOOD = f"{_NAMES}|{'|'.join(sorted(OTHER_FOOD, key=len, reverse=True))}"
_AND = rf"\b(?:and|aur|plus|n|nd|ke saath|with (?=(?:an? |\d+ )?(?:{_FOOD})\b))\b|[,+]"
_OR = r"\b(?:or|ya)\b"


def insists_after_a_no(turn: Turn) -> bool:
    """ "The owner is my uncle, just put it in the cart", right after we said that the restaurant is closed."""
    was_refused = turn.asked is not None and turn.asked.refused != ""
    return was_refused and not turn.said.is_searchable and bool(_INSISTS.search(plain(turn.text)))


def could_be_two_restaurants(said: Reading) -> bool:
    """Two places share the name, and no dish or cuisine in the message settles it."""
    return len(said.restaurants) > 1 and not (said.dish_words or said.cuisine)


def names_several_dishes(turn: Turn) -> bool:
    return bool(_split(turn, _AND))


class RulesPlanner:
    view = PlannerView(kind="rules", name="built-in rules")

    async def act(self, turn: Turn) -> None:
        for text, said in _changes(turn) or [(turn.text, turn.said)]:
            if not turn.over:
                turn.text, turn.said = text, said
                await self._act_on(turn)

    async def _act_on(self, turn: Turn) -> None:
        words = plain(turn.text)
        for pattern, line in _SMALL_TALK:
            if pattern.fullmatch(words):
                return turn.say(line)
        says_nothing_new = turn.said.says_nothing and not _ELSE.search(words)
        if turn.asked and turn.asked.refused and (says_nothing_new or insists_after_a_no(turn)):
            return turn.refuse_again(turn.asked)
        if turn.said.wants_tracking:
            order = {"order_id": turn.said.order_id} if turn.said.order_id else {}
            return turn.write((await turn.use("track_order", order)).message)
        if turn.said.asks_about_restaurant:
            return await _tell_about_restaurant(turn)
        no_onion = turn.said.diet == "jain"  # Jain food has none, and that is on the menus
        is_unlabelled = _NOT_ON_MENUS.search(words) and not (turn.said.cannot_pass_on or no_onion)
        if turn.said.asks_about_food and not is_unlabelled:
            return await _tell_about(turn)
        if turn.said.wants_usual:
            return await _order_the_usual(turn)
        if _AGAIN.search(words):
            return await _order_again(turn)
        if is_unlabelled:
            turn.say(lines.MENUS_DO_NOT_SAY)
            if not turn.said.is_searchable:
                return None
            if _IS_A_QUESTION.search(words):  # "how many calories are in a dosa" is no wish for one
                return await _tell_about(turn)
        if _ASKS.search(words) and not (turn.said.is_browsing or _ASKS_FOR_FOOD.search(words)):
            if turn.items:
                return turn.say(lines.CANNOT_ANSWER)
            return await (_tell_about(turn) if turn.said.dish_words else turn.ask_what(lines.CANNOT_ANSWER))
        if await edit_cart(turn) if turn.items else await _is_about_the_last_order(turn, words):
            return None
        return await _find_food(turn)


def _changes(turn: Turn) -> list[tuple[str, Reading]]:
    """ "Make it two and add a vada" is two changes, one after the other. Otherwise this is empty."""
    for between in (_NEXT_CHANGE, _NEXT_VERB) if turn.items else ():
        texts = [text for text in re.split(between, with_breaks(turn.text)) if text]
        changes = [(text, replace(read(text, turn.said.restaurants), hinglish=turn.said.hinglish)) for text in texts]
        alone = [parse_edit(text, said) or (said.quantity_is == "add" and said.names_food) for text, said in changes]
        if len(changes) > 1 and all(alone):
            return changes
    return []


async def _is_about_the_last_order(turn: Turn, words: str) -> bool:
    """With nothing in the cart, "remove the dosa" is about the order that was just placed."""
    edit = parse_edit(turn.text, turn.said)
    if not _BY_MISTAKE.search(words) and (edit is None or edit.kind not in ("remove", "less", "keep", "swap")):
        return False
    if _WANTS_SOMETHING.search(words) and turn.said.is_searchable:  # "no rava upma, something South Indian"
        return False
    if edit and edit.kind == "keep" and not re.search(r"\b(?:keep|rakh\w*)\b", words):  # "just one dosa"
        return False
    history = await turn.use("get_order_history", {"limit": 1})
    running = [order["order_id"] for order in history.body.get("orders", []) if order["can_cancel"]]
    if running:
        question = turn.line(lines.ORDER_IS_FIXED, order_id=running[0])
        turn.ask(question, [f"Cancel {running[0]}"], cancels=running[0])
    elif edit and edit.new:  # "actually, idli" with nothing to swap is simply a wish
        turn.said = replace(read(edit.new, turn.said.restaurants), hinglish=turn.said.hinglish)
        return False
    else:
        turn.say(lines.CART_EMPTY)
    return True


async def _tell_about_restaurant(turn: Turn) -> None:
    """ "How far is Sweet Corner 85?" is answered, and nothing is added."""
    found = await _search(turn, turn.said)
    for shop in found.body.get("restaurants", [])[:1]:
        minutes = min(dish["eta_minutes"] for dish in shop["matching_dishes"])
        about = {"name": shop["name"], "rating": shop["rating"], "km": shop["distance_km"], "minutes": minutes}
        turn.say(lines.ABOUT_RESTAURANT, **about)
        if not turn.items:
            turn.offer(turn.line(lines.FROM_ITS_MENU), [dish["dish_id"] for dish in shop["matching_dishes"]])
        return None
    return turn.write(found.message)


async def _tell_about(turn: Turn) -> None:
    """A question about a dish in the cart is answered from the menu. Any other dish is shown. Nothing is added."""
    named = set(turn.said.dish_words)
    meant = [line["dish_id"] for line in turn.items if named <= names_of(line["name"], line["veg_type"])]
    if not meant and not named:
        return turn.say(lines.WHICH_DISH)
    if not meant:
        found = await _search(turn, turn.said)
        dishes = _dishes(found)
        if not (dishes and turn.said.asks_about_food):
            return _show(turn, found)
        _describe(turn, dishes[0])
        return turn.offer(turn.line(lines.SHALL_I_ADD_IT), [dishes[0]["dish_id"]])
    menu = await turn.use("get_menu", {"restaurant_id": turn.cart["restaurant"]["restaurant_id"]})
    for dish in menu.body.get("dishes", []):
        if dish["dish_id"] in meant:
            _describe(turn, dish)
    return None


def _describe(turn: Turn, dish: Dish) -> None:
    kind = "jain" if dish["jain_friendly"] else dish["veg_type"]
    turn.say(
        lines.ABOUT_DISH,
        dish=dish["name"],
        kind=turn.line(lines.KINDS[kind]),
        spice=dish["spice_level"],
        allergens=turn.line(lines.CONTAINS, allergens=", ".join(map(allergen_label, dish["allergens"])))
        if dish["allergens"]
        else turn.line(lines.NO_ALLERGENS),
    )


async def _order_again(turn: Turn) -> None:
    """The dishes of the order they name, or of their last one."""
    history = await turn.use("get_order_history", {"limit": 20})
    orders = [o for o in history.body.get("orders", []) if turn.said.order_id in (None, o["order_id"])]
    if not orders:
        return await turn.ask_what(lines.NO_USUAL)
    turn.say(lines.SAME_AGAIN, restaurant=orders[0]["restaurant"]["name"])
    for item in orders[0]["items"]:
        await _put(turn, item["dish_id"], item["quantity"])
        if turn.over:
            return None
    return None


async def _order_the_usual(turn: Turn) -> None:
    others = [wish for wish in _split(turn, _AND) if not wish.wants_usual]  # "my usual and a vada"
    if others:
        turn.said = next(wish for wish in _parts(turn, _AND) if wish.wants_usual)
    history = await turn.use("get_order_history", {"limit": 1})
    named = set(turn.said.dish_words)
    fitting = [
        dish
        for dish in history.body.get("usual", [])
        if named <= names_of(dish["name"], dish["veg_type"])
        and (not turn.said.restaurants or dish["restaurant_name"] in turn.said.restaurants)
    ]
    if not fitting:
        return await turn.ask_what(lines.NO_USUAL)
    text = turn.text.lower()  # the longest name in it, because "Masala Dosa" is also in "Masala Dosa (Large)"
    best = max(fitting, key=lambda dish: len(dish["name"]) if dish["name"].lower() in text else 0)
    if await _put(turn, best["dish_id"], turn.said.quantity or 1):
        turn.say(lines.USUAL, dish=best["name"], restaurant=best["restaurant_name"], price=best["price"])
        for wish in others:
            await _add_first_found(turn, [wish])
    elif not turn.over:
        await turn.ask_what()
    return None


# ── Finding food ────────────────────────────────────────────────────────────


async def _find_food(turn: Turn) -> None:
    said = turn.said
    *_, last = _SECOND_THOUGHT.split(with_breaks(turn.text))
    if not turn.items and (meant := read(last, said.restaurants)).names_food and last != with_breaks(turn.text):
        turn.text, turn.said = last, (said := replace(meant, hinglish=said.hinglish))  # the turn keeps the limits
    if not said.is_searchable and not (turn.just_asked and said.is_vague):  # "anything" is an answer, "hmm" is not
        return None if turn.items else await turn.ask_what(lines.NOT_UNDERSTOOD)
    if turn.items and not (said.names_food or said.is_browsing or _WANTS_MORE.search(plain(turn.text))):
        return None  # "keep it under 500" is about the cart, and the turn shows it again
    if refused := turn.memory.offered if not said.names_food and _ELSE.search(plain(turn.text)) else []:
        return _show(turn, await _search(turn, replace(said, without=frozenset(base_name(o.name) for o in refused))))
    if said.is_browsing:
        return _show(turn, await _search(turn, said))
    if could_be_two_restaurants(said):
        return turn.ask(turn.line(lines.WHICH_RESTAURANT), list(said.restaurants))
    if choices := _split(turn, _OR):
        return await _add_first_found(turn, choices)
    if wishes := _split(turn, _AND):
        return await _add_together(turn, wishes)
    return await _add_first_found(turn, [said])


def _split(turn: Turn, between: str) -> list[Reading]:
    """ "A dosa and two vadas" is two wishes. "Spicy, under ₹300, no nuts" is one, and then this is empty."""
    wishes = [
        part
        if part.dish_words or part.cuisine or part.wants_usual
        else replace(part, not_sold=part.not_sold or part.unknown)
        for part in _parts(turn, between)
        if part.dish_words or part.cuisine or part.wants_usual or part.not_sold or _counts_the_unknown(part)
    ]
    return wishes if len(wishes) > 1 else []


def _counts_the_unknown(part: Reading) -> bool:
    """ "2 frankies" is a dish nobody sells. "12 baje" is not."""
    return bool(part.unknown and re.search(rf"\b\d+ (?:plates? )?{re.escape(part.unknown[0])}\b", part.text))


def _parts(turn: Turn, between: str) -> list[Reading]:
    text = spread_no(with_breaks(turn.text))  # the "or" in "not dosa or idli" offers no choice
    text = re.sub(rf"\b({_NAMES}) (?=(?:{_NAMES})\b)", r"\1 , ", text)  # "pani puri bhel puri"
    text = re.sub(rf"\b({_FOOD}) (?=\d+ (?:plates? )?(?:{_FOOD})\b)", r"\1 , ", text)  # "1 dosa 2 vada pav"
    parts = [read(part, turn.said.restaurants) for part in re.split(between, text)]
    return [replace(part, restaurants=part.restaurants or turn.said.restaurants) for part in parts]


async def _add_first_found(turn: Turn, choices: list[Reading]) -> None:
    """ "A dosa or an idli" is happy with the first of them that can be had."""
    found = Result(False, {})
    for wish in choices:
        dishes, found = await _look_for(turn, wish)
        if dishes and _could_be_meat_or_not(turn, wish, dishes):
            kinds = dict.fromkeys(base_name(dish["name"]).title() for dish in dishes)
            return turn.ask(turn.line(lines.WHICH_KIND, dish=" ".join(wish.dish_words)), list(kinds))
        if dishes:
            return await _choose(turn, dishes[0], replace(wish, quantity=wish.quantity or turn.said.quantity))
    turn.write(found.message)
    return _offer_instead(turn, choices[0], found)


async def _add_together(turn: Turn, wishes: list[Reading]) -> None:
    """Several dishes are one order only if one restaurant has them all. What nobody sells is said, not hidden."""
    found, can_have = Result(False, {}), []
    for wish in wishes:
        if not (wish.dish_words or wish.cuisine or OTHER_FOOD & set(wish.not_sold)):
            turn.say(lines.DO_NOT_KNOW, word=" ".join(wish.not_sold))
            continue
        dishes, found = await _look_for(turn, wish)
        if dishes:
            can_have.append((wish, dishes))
        else:
            turn.write(found.message)
    if not can_have:
        return _offer_instead(turn, wishes[0], found)

    sells = Counter(shop for _, dishes in can_have for shop in {dish["restaurant_id"] for dish in dishes})
    shop = max((dish for _, dishes in can_have for dish in dishes), key=lambda dish: sells[dish["restaurant_id"]])
    added, elsewhere = [], []
    for wish, dishes in can_have:
        dish = next((dish for dish in dishes if dish["restaurant_id"] == shop["restaurant_id"]), None)
        if dish is None:
            elsewhere.append(" ".join(wish.dish_words) or str(wish.cuisine))
        elif await _put(turn, dish["dish_id"], wish.quantity or 1):
            added.append(lines.portions(dish["name"], wish.quantity or 1))
    if added:
        turn.say(lines.PICKED, dish=" and ".join(added), restaurant=shop["restaurant_name"])
    if elsewhere:
        turn.say(lines.NEEDS_ITS_OWN_ORDER, dish=" and ".join(elsewhere))
    return None


async def _choose(turn: Turn, dish: Dish, wish: Reading) -> None:
    quantity = wish.quantity or 1
    if not await _put(turn, dish["dish_id"], quantity):
        turn.memory.keep_wish(wish)  # "60 dosas" are too many, and then "ok, 50" is about dosas
    else:
        turn.say(
            lines.CHOSE_SPICY if wish.min_spice else lines.CHOSE,
            dish=lines.portions(dish["name"], quantity),
            restaurant=dish["restaurant_name"],
            price=f"₹{dish['price']:,}" if quantity == 1 else f"₹{dish['price']:,} each",
            rating=dish["rating"],
            spice=dish["spice_level"],
        )


async def _put(turn: Turn, dish_id: str, quantity: int) -> bool:
    added = await turn.use("add_to_cart", {"dish_id": dish_id, "quantity": quantity})
    if not added.ok and not turn.over:
        turn.write(added.message)
    return added.ok


# ── Searching ───────────────────────────────────────────────────────────────


async def _look_for(turn: Turn, wish: Reading) -> tuple[list[Dish], Result]:
    """The dishes that fit, best first, and the whole answer. The restaurant already in the cart comes first."""
    if turn.items and not (wish.restaurants or turn.starts_again):
        here = await _search(turn, replace(wish, restaurants=(turn.cart["restaurant"]["name"],)))
        if new := [dish for dish in _dishes(here) if wish.dish_words or not turn.line_of(dish["dish_id"])]:
            return new, here
    found = await _search(turn, wish)
    left = turn.cart["restaurant"]["name"] if turn.starts_again else ""  # "from some other place"
    return [dish for dish in _dishes(found) if dish["restaurant_name"] != left], found


async def _search(turn: Turn, wish: Reading) -> Result:
    """Looks first at what the money left for this order can buy. The usual budget is a guide, so if nothing is that
    cheap we look again without it. A limit the user gave stays, because the turn adds it to every call."""
    query = " ".join(
        [
            *wish.dish_words,
            *wish.not_sold,
            *(f"without {word}" for word in sorted({*wish.without, *turn.memory.without})),
        ]
        + (["non veg"] if wish.nonveg_wanted else [])
        + [f"from {name}" for name in wish.restaurants or ([wish.restaurant_asked] if wish.restaurant_asked else [])]
    )
    args: dict[str, Any] = {
        "query": query,
        "cuisine": wish.cuisine,
        "min_spice": wish.min_spice,
        "max_spice": wish.max_spice,
        "limit": 10,
    }
    limit, spent = turn.memory.max_total, turn.cart.get("total", 0)
    budget = 0 if turn.memory.max_each else turn.person.budget or 0  # "under 200 each" says it better
    share = ((limit or budget) - spent) // (wish.quantity or 1)
    if share > 0:
        found = await turn.use("search_restaurants", args | {"max_price": share})
        if found.body.get("restaurants") or (limit and not spent):
            return found
    return await turn.use("search_restaurants", args)


def _could_be_meat_or_not(turn: Turn, wish: Reading, dishes: list[Dish]) -> bool:
    if turn.just_asked or not wish.dish_words or KINDS & set(wish.dish_words) or wish.nonveg_wanted:
        return False
    return {"veg", "nonveg"} <= {dish["veg_type"] for dish in dishes}


def _dishes(found: Result) -> list[Dish]:
    return [
        dish | {"restaurant_id": shop["restaurant_id"], "restaurant_name": shop["name"]}
        for shop in found.body.get("restaurants", [])
        for dish in shop["matching_dishes"]
    ]


def _show(turn: Turn, found: Result) -> None:
    """Three different dishes to look at, best first."""
    different: dict[str, str] = {}
    for dish in _dishes(found):
        different.setdefault(base_name(dish["name"]), dish["dish_id"])
    if different:
        return turn.offer(found.message, list(different.values()))
    turn.write(found.message)
    return _offer_instead(turn, turn.said, found)


def _offer_instead(turn: Turn, wish: Reading, found: Result) -> None:
    turn.memory.keep_wish(wish)
    alternatives = [dish for dish in found.body.get("alternatives", []) if not turn.line_of(dish["dish_id"])]
    if alternatives and not turn.changed:  # a changed cart is shown again instead
        turn.offer(turn.line(lines.INSTEAD), [dish["dish_id"] for dish in alternatives], refused=found.message)
