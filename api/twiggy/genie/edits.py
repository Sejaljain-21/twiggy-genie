"""Changes to a cart, said in words: "make it two", "swap the vada for idli", "bas dosa rakho".

The simple rules use this. A language model reads such sentences by itself and calls the same tools.
"""

import re
from dataclasses import replace
from typing import Any

from twiggy.domain.consent import answer
from twiggy.domain.reading import TAKES_OUT_AN_INGREDIENT, Reading, read
from twiggy.domain.words import DISH_NAMES, base_name, names_of, plain
from twiggy.genie import lines
from twiggy.genie.memory import Edit
from twiggy.genie.turn import Turn

Dish = dict[str, Any]

# ── Reading ─────────────────────────────────────────────────────────────────

_DIRECTION = {
    "milder": r"(?:less|kam|not so|not that|not too) (?:spicy|teekh\w+|hot|mirch\w*)|milder|mild",
    "spicier": r"(?:more|zyada|extra|aur) (?:spicy|teekh\w+|mirch\w*)|spicier|hotter",
    "cheaper": r"cheaper|cheapest|less expensive|sast[aei]",
    "faster": r"faster|fastest|quicker|quickest|jaldi (?:aane )?wal[aei]",
}
_ANY_DIRECTION = "|".join(_DIRECTION.values())

_SWAPS = [
    re.compile(pattern)
    for pattern in (
        r"\b(?:swap|replace|change|exchange|switch)(?: out)? (?P<old>.+?) (?:for|with|to|by|into) (?P<new>.+)",
        r"(?P<old>.+?) (?:ki|ke) (?:jagah|badle|bajaye?)(?: (?:par|pe|mein))? (?P<new>.+)",
        r"(?P<old>.*?)(?: ?\b(?:hata|nika+l)\w*)?(?: (?:do|dijiye|de))?"  # "vada pav hata do, uski jagah pav bhaji"
        r" ?\b(?:is|us) ?k[ie] (?:jagah|badle)(?: (?:par|pe|mein))? (?P<new>.+)",
        r"(?P<new>.+?) instead of (?P<old>.+)",
        rf"\b(?:make|change) (?P<old>.+?) (?P<new>{_ANY_DIRECTION})\b",
        r"(?P<old>)(?P<new>.+?) instead\b",
        r"^(?P<old>[a-z ]+?) hata(?: ke| kar|ke|kar) (?P<new>.+)",
        r"^(?!nahi |haan |ok )(?P<old>[a-z ]+?) nahi "
        r"(?!chahiye|hai|hoga|ho\b|kar|kha|man?g|chalega|to\b|na\b)(?P<new>.+)",
        r"(?P<old>.*?) ?nahi chahiye(?: tha)? (?:mujhe )?(?P<new>.+?) chahiye(?: tha)?$",
        r"\b(?:do not|don'?t|did not|didn'?t) want (?P<old>.+?) i (?:want|wanted) (?P<new>.+)",
    )
]
_NEW_NUMBER = re.compile(  # "make it 2 instead of 3" swaps no dish
    r"\b(\d+) instead of \d+\b|\b\d+ ki jagah (\d+)\b|\b(?:quantity|number)(?: ko| to| is)* (\d+)\b"
)
_CORRECTION = re.compile(  # "no wait make that mutton", "nahi mutton wali", "leave it, get me idli"
    r"^(?:(?:ok|haan|yes|oh) )*"
    r"(?:(?:no|nahi|nah|wait|sorry|oops|actually|(?:leave|forget|skip) (?:it|that|this)) )+(.+)"
    r"|^(?:make|change) (?:it|that|this)(?: to)? (.+)"
    r"|^(?:i would|i'd|id|i will|i'll) rather (?:have|take|get|eat|go for|go with) (.+)"
)
_EMPTY = re.compile(
    r"\b(?:empty|clear|reset) (?:my |the |this )?(?:cart|everything|all)\b"
    r"|\bcart (?:ko )?(?:khaa?li|saaf|empty|clear)\b|\bstart (?:over|again|fresh)\b"
)
_KEEP = re.compile(r"\b(?:keep only|only keep|just keep)\b|\b(?:bas|sirf|only|just)\b.*\brakh\w*")
_ONLY = re.compile(  # "just the dosa", but not "just remove the dosa" or "just one more dosa"
    r"^(?:(?:ok|okay|theek|hai|no|nahi|haan|accha|actually) )*(?:just|only|sirf|bas)\b"
    r"(?! (?:remove|delete|drop|cancel|take|leave|add|make|swap|replace|another|\d+ (?:more|less|aur|kam))\b)"
    r"(?!.*\b(?:hata|nika+l)\w*$)"
)
_REMOVE = re.compile(
    r"\b(?:remove|delete|drop|cancel|skip|take out|leave out|hata\w*|nika+l\w*)\b|\btake (?:[a-z ]+ )?off\b"
    r"|\b(?:do not|don'?t) want\b(?! to (?:spend|pay|wait|go)\b)|\bnahi chahiye\b|\brehne d\w+"
)
_ONE_LESS = re.compile(
    r"\b(?:1|one|ek) (?:less|fewer|kam)\b|\breduce\b.*\bby (?:one|1)\b|\b(?:remove|take out|hatao) (?:one|1|ek)$"
)
_ALL = re.compile(r"\b(?:all|both|everything|every|each|sab|sabhi|saare|dono|teeno)\b")
_ANOTHER = re.compile(r"\b(?:something|anything|else|another|kuch|other)\b")
_SOMETHING_ELSE = re.compile(r"^(?!.*\b(?:no|nothing|nahi)\b).*\b(?:something else|kuch aur)\b")
_ON_TOP = re.compile(r"\b(?:add|also|too|bhi|daal|with|saath)\b")
_ELSEWHERE = re.compile(
    r"\b(?:other|another|different) (?:place|restaurant|shop)\b|\bsomewhere else\b|\bkahin aur\b"
    r"|\b(?:doosr|dusr)[ei] (?:jagah|restaurant)\b"
)
_AS_WELL = re.compile(r"\b(?:add|also|too|another|more|aur|bhi|daal)\b")
_POSITION = [
    re.compile(rf"\b(?:{words})\b")
    for words in ("first|1st|pehl[aei]", "second|2nd|doosr[aei]|dusr[aei]", "third|3rd|teesr[aei]")
]


def parse_edit(text: str, said: Reading) -> Edit | None:
    """What a message wants changed in a cart that has food in it. None if it asks for something else."""
    words = plain(text)
    if _EMPTY.search(words):
        return Edit(kind="remove", old="everything")
    if found := _NEW_NUMBER.search(words):
        return Edit(kind="set", old=words, number=int(next(filter(None, found.groups()))))
    for pattern in _SWAPS:
        if found := pattern.search(words):
            return Edit(kind="swap", old=found["old"], new=found["new"])
    if _KEEP.search(words) or (_ONLY.search(words) and said.dish_words):
        return Edit(kind="keep", old=words)
    if _ONE_LESS.search(words):
        return Edit(kind="less", old=words)
    if any(re.search(pattern, words) for pattern in TAKES_OUT_AN_INGREDIENT):
        return None  # a rule for the whole cart, and the next preview finds the dish that breaks it
    if _REMOVE.search(words):  # "remove one dosa" leaves the other one
        return Edit(kind="less" if said.quantity else "remove", old=words, number=said.quantity or 1)
    if said.quantity_is == "double":
        return Edit(kind="double", old=words if said.dish_words else "everything")
    if said.quantity is not None and said.quantity_is in ("set", "add"):
        return Edit(kind=said.quantity_is, old=words, number=said.quantity)
    if re.search(rf"\b(?:{_ANY_DIRECTION})\b", words) and not said.dish_words and not said.cuisine:
        return Edit(kind="compare", new=words)
    if _SOMETHING_ELSE.search(words) and not (_ON_TOP.search(words) or said.is_searchable):
        return Edit(kind="swap", new="something else")
    if _AS_WELL.search(words) or said.min_spice or said.max_spice is not None:
        return None
    if said.dish_words and (found := _CORRECTION.search(words)):
        return Edit(kind="swap", new=next(filter(None, found.groups())))
    if said.quantity and not said.names_food:  # "3 plate", "we are five"
        return Edit(kind="set", number=said.quantity)
    return Edit(kind="named", old=words, number=said.quantity or 0) if said.dish_words else None


# ── Doing ───────────────────────────────────────────────────────────────────


def swaps_the_only_dish(turn: Turn) -> bool:
    """ "Get me a biryani instead", with one dish in the cart. It may come from any restaurant, and there is nothing to
    ask about, because the dish that goes is the one they no longer want."""
    if len(turn.items) != 1 or not turn.said.dish_words:
        return False
    if turn.asked and turn.asked.swaps and (turn.said.you_choose or answer(turn.text) == "yes"):
        return True  # "Should I swap it for the biryani?" - "you pick"
    edit = parse_edit(turn.text, turn.said)
    return bool(_ELSEWHERE.search(plain(turn.text)) or (edit and edit.kind == "swap"))


def is_a_new_number_past_a_limit(turn: Turn) -> bool:
    """ "Make it two" with one dish in the cart and a price limit from an earlier message. There is nothing to work
    out, and a model that was told the limit asks about it and changes nothing."""
    said, kept = turn.said, turn.memory
    if len(turn.items) != 1 or turn.just_asked or not (kept.max_total or kept.max_each):
        return False
    if said.is_searchable or said.diet or said.avoid or said.avoid_other or said.without:
        return False
    edit = parse_edit(turn.text, said)
    return edit is not None and edit.kind in ("set", "add", "double")


def is_swap(turn: Turn) -> bool:
    edit = parse_edit(turn.text, turn.said)
    return edit is not None and edit.kind == "swap"


def wants_another_from_this_menu(turn: Turn) -> bool:
    """ "Swap the paneer for something less spicy": no dish is named, and the kitchen stays the same."""
    if not turn.items or turn.said.quantity or _ELSEWHERE.search(plain(turn.text)):
        return False
    edit = parse_edit(turn.text, turn.said)
    if edit is None or edit.kind not in ("swap", "compare"):
        return False
    new = read(edit.new)
    heat = rf"\b(?:{_DIRECTION['milder']}|{_DIRECTION['spicier']})\b"
    return not (new.dish_words or new.cuisine) and re.search(heat, edit.new) is not None


async def edit_cart(turn: Turn) -> bool:
    """Does what the message wants changed. False if it is not about what is in the cart."""
    edit = parse_edit(turn.text, turn.said)
    if turn.asked and turn.asked.edit and (edit is None or edit.kind == "named"):  # "which one?" - "the mysore"
        edit = turn.asked.edit.model_copy(update={"old": plain(turn.text)})
    if edit is None or (edit.new == "something else" and turn.asked and turn.asked.kind == "offer"):
        return False  # none of the dishes on the card, so a search shows others
    if _ELSEWHERE.search(plain(turn.text)) and turn.said.dish_words and len(turn.items) == 1:
        turn.starts_again = True
        return False
    new = " ".join(read(edit.new).dish_words) if edit.kind == "swap" and not edit.old else ""
    if new and any(base_name(line["name"]) == new for line in turn.items):  # "actually, the masala dosa is fine"
        edit = Edit(kind="named", old=edit.new)

    about = read(edit.old)
    if edit.kind == "add" and about.unknown and not about.dish_words:
        return False  # "add 2 frankies" must not add two more of what is there
    named = (*about.dish_words, *about.not_sold) or tuple(about.without)  # "skip the idli"
    if edit.kind == "named" and " ".join(named) in DISH_NAMES:  # "masala dosa" is not the mysore masala dosa
        found = [line for line in turn.items if base_name(line["name"]) == " ".join(named)]
    else:
        found = _lines_meant(turn, edit.old, named)
    if not found:
        if edit.kind in ("add", "named"):
            return False  # a dish that is not in the cart yet, so a search will find it
        turn.say(lines.NOT_IN_CART, asked=" ".join(named), dishes=_names(turn.items))
        return True
    said = turn.said
    breaking = [line for line in turn.items if not turn.may_eat(line)]
    # "I am allergic to peanuts, get something else", "she cannot have gluten, take out whatever has it"
    is_about_the_rule = edit.kind in ("swap", "remove") and not named and (said.avoid or said.avoid_other or said.diet)
    if is_about_the_rule and breaking:
        found = breaking
    several = (
        is_about_the_rule
        or edit.kind in ("keep", "double")
        or _ALL.search(edit.old)
        or (edit.kind == "named" and not edit.number)
    )
    if len(found) > 1 and not several:
        turn.ask(turn.line(lines.WHICH_LINE), [_spelled_out(edit, line) for line in found], edit)
        return True

    match edit.kind:
        case "keep":
            await _set([(line, 0) for line in turn.items if line not in found], turn)
        case "remove":
            await _set([(line, 0) for line in found], turn)
        case "double":
            await _set([(line, line["quantity"] * 2) for line in found], turn)
        case "set":
            await _set([(line, edit.number) for line in found], turn)
        case "less":
            await _set([(line, max(0, line["quantity"] - edit.number)) for line in found], turn)
        case "named" if edit.number:
            await _set([(line, edit.number) for line in found], turn)
        case "named":
            turn.say(lines.ALREADY_THERE, dish=_names(found))
        case "add":
            await _set([(found[0], found[0]["quantity"] + edit.number)], turn)
        case "swap" | "compare":
            return all([await _swap(turn, line, edit) for line in found if not turn.over])
    return True


def _lines_meant(turn: Turn, words: str, named: tuple[str, ...]) -> list[Dish]:
    for position, pattern in enumerate(_POSITION):
        if pattern.search(words) and position < len(turn.items):
            return [turn.items[position]]
    if named:
        exact = [line for line in turn.items if base_name(line["name"]) == " ".join(named)]
        return exact or [line for line in turn.items if set(named) <= _words(line)]
    if _ALL.search(words) or len(turn.items) == 1:
        return turn.items
    last = turn.line_of(turn.memory.last_dish_id)
    return [last] if last else turn.items


async def _set(changes: list[tuple[Dish, int]], turn: Turn) -> None:
    now, gone = [], []
    for line, quantity in changes:
        result = await turn.use("update_cart_item", {"dish_id": line["dish_id"], "quantity": quantity})
        if not result.ok:
            turn.write(result.message)
        elif quantity:
            now.append(f"{quantity} × {line['name']}")
        else:
            gone.append(line["name"])
    if gone:
        turn.say(lines.TOOK_OUT, dishes=", ".join(gone))
    if now:
        turn.say(lines.THAT_MAKES, dishes=", ".join(now))
    if not turn.items:
        turn.say(lines.CART_EMPTY)


async def _swap(turn: Turn, line: Dish, edit: Edit) -> bool:
    menu = await turn.use("get_menu", {"restaurant_id": turn.cart["restaurant"]["restaurant_id"]})
    dishes = menu.body.get("dishes", [])
    now = next(dish for dish in dishes if dish["dish_id"] == line["dish_id"])
    named = read(edit.new).dish_words
    direction = next((name for name, words in _DIRECTION.items() if re.search(rf"\b(?:{words})\b", edit.new)), None)

    others = [d for d in dishes if d["can_order"] and turn.may_eat(d) and d["dish_id"] != now["dish_id"]]
    if _ANOTHER.search(edit.new):  # "for something milder" is another dish, "make it milder" can be the same one
        others = [
            d for d in others if base_name(d["name"]) != base_name(now["name"]) and not turn.line_of(d["dish_id"])
        ]
    fitting = [dish for dish in others if set(named) <= _words(dish) and _goes(direction, now, dish)]
    fitting.sort(key=lambda dish: _closeness(dish, now, named))
    if not fitting:
        if named and not direction:
            turn.starts_again = len(turn.items) == 1
            turn.said = replace(read(edit.new, turn.said.restaurants), hinglish=turn.said.hinglish)
            return False  # not sold here, so a search will find it
        turn.say(lines.NOTHING_LIKE_THAT, restaurant=turn.cart["restaurant"]["name"], dish=now["name"])
        return True

    in_reach = [dish for dish in fitting if _within_limits(turn, line, dish)]
    fitting = in_reach or fitting
    # "Something cheaper" names no dish, so it is offered. A dish they cannot eat has to go in any case.
    if edit.kind == "compare" or not (named or direction or not turn.may_eat(now)):
        distinct = {base_name(dish["name"]): dish["dish_id"] for dish in reversed(fitting)}
        turn.offer(
            turn.line(lines.INSTEAD_OF, dish=now["name"]), list(distinct.values())[::-1], instead_of=now["dish_id"]
        )
        return True

    best = fitting[0]
    swapped = await turn.use("update_cart_item", {"dish_id": now["dish_id"], "swap_for_dish_id": best["dish_id"]})
    if swapped.ok:
        turn.say(lines.SWAPPED, old=now["name"], new=best["name"], price=best["price"], spice=best["spice_level"])
    else:
        turn.write(f"{best['name']}: {swapped.message}")
    return True


def _goes(direction: str | None, now: Dish, dish: Dish) -> bool:
    match direction:
        case "milder":
            return dish["spice_level"] < now["spice_level"]
        case "spicier":
            return dish["spice_level"] > now["spice_level"]
        case "cheaper":
            return dish["price"] < now["price"]
        case "faster":
            return (dish["eta_minutes"] or 0) < (now["eta_minutes"] or 0)
        case _:
            return True


def _closeness(dish: Dish, now: Dish, named: tuple[str, ...]) -> tuple[float, ...]:
    """The same kind of dish first, then one that does not cost more, then the best rated."""
    return (
        base_name(dish["name"]) != " ".join(named) if named else 0,
        -len({*base_name(dish["name"]).split()} & {*base_name(now["name"]).split()}),
        dish["price"] > now["price"],
        -dish["rating"],
        dish["price"],
    )


def _within_limits(turn: Turn, line: Dish, dish: Dish) -> bool:
    total = turn.cart["total"] - line["line_total"] + line["quantity"] * dish["price"]
    kept = turn.memory
    return (
        (kept.max_total is None or total <= kept.max_total)
        and (kept.max_each is None or dish["price"] <= kept.max_each)
        and (kept.max_eta is None or (dish["eta_minutes"] or 0) <= kept.max_eta)
    )


# ── Names ───────────────────────────────────────────────────────────────────


def _words(dish: Dish) -> set[str]:
    return names_of(dish["name"], dish["veg_type"])


def _names(items: list[Dish]) -> str:
    return ", ".join(item["name"] for item in items)


def _spelled_out(edit: Edit, line: Dish) -> str:
    """The same request with the dish in it, so tapping a choice says everything."""
    name = line["name"]
    return {
        "remove": f"Remove the {name}",
        "less": f"Remove {edit.number} {name}",
        "set": f"Make the {name} {edit.number}",
        "add": f"{edit.number} more {name}",
        "swap": f"Swap the {name} for {edit.new}",
        "compare": f"Swap the {name} for {edit.new}",
        "named": f"Make the {name} {edit.number}",
    }[edit.kind]
