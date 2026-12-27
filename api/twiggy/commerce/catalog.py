"""Finding food: search and menus.

A search loads the user's city (about 500 dishes) and narrows it in Python, one question at a time: what was asked
for, which of those are open, which are safe for this user, which fit the limits. Each step remembers what it left
out, so an empty answer can say why. It also means the safety rules exist once, not again in SQL.
"""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from difflib import get_close_matches
from itertools import zip_longest
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from twiggy.commerce.views import (
    DishHit,
    DishView,
    MenuDish,
    MenuView,
    NearbyView,
    RestaurantHit,
    RestaurantView,
    SearchView,
    ShopCard,
)
from twiggy.db.models import Dish, Restaurant, User
from twiggy.domain.errors import Refusal
from twiggy.domain.eta import distance_km, travel_minutes
from twiggy.domain.labels import about, count
from twiggy.domain.reading import Reading, read
from twiggy.domain.safety import DIET_LABELS, Eater, allergen_label, problems, tighten
from twiggy.domain.words import CUISINES, base_name, is_a_dish, kind_of, names_of, plain

DISHES_PER_RESTAURANT = 4
KNOWN_FOR = 3
SortBy = Literal["rating", "price", "eta"]


@dataclass(frozen=True)
class Wants:
    """What a search asks for. Everything is optional, and everything narrows."""

    query: str = ""
    cuisine: str | None = None
    max_price: int | None = None
    min_rating: float | None = None
    max_eta_minutes: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    sort_by: SortBy | None = None
    limit: int = 5


@dataclass(frozen=True)
class Option:
    """A dish as this user would get it."""

    dish: Dish
    km: float
    eta: int

    @property
    def shop(self) -> Restaurant:
        return self.dish.restaurant


@dataclass(frozen=True)
class Narrowed:
    """What was left of a city's dishes after each question."""

    asked: list[Option]
    open_now: list[Option]
    safe: list[Option]
    fitting: list[Option]


# ── Search ──────────────────────────────────────────────────────────────────


def _with_known_cuisine(wants: Wants) -> Wants:
    """ "chinese" means "Chinese". A cuisine that no menu has, such as "Thai", is looked for like any other word."""
    if not wants.cuisine:
        return wants
    known = next((cuisine for cuisine in CUISINES if cuisine.lower() == wants.cuisine.strip().lower()), None)
    return replace(wants, cuisine=known, query=wants.query if known else f"{wants.cuisine} {wants.query}")


async def search(db: AsyncSession, user: User, eater: Eater, wants: Wants) -> SearchView:
    options = [option_for(dish, user) for dish in await _dishes_in(db, user.city)]
    shop_names = sorted({o.shop.name for o in options})
    # The query may be a whole sentence ("spicy under 300, no peanuts"), so its limits count too.
    wants = _with_known_cuisine(wants)
    said = read(wants.query, shop_names)
    wants = _with_limits_from(said, wants)
    eater = tighten(eater, said.diet, said.avoid, said.avoid_other)

    left = _narrow(options, said, wants, eater)
    if not left.asked and wants.cuisine == "Street Food" and "chaat" in plain(wants.query):
        # In a city without a street food restaurant, "chaat" can still be a dish.
        said, wants = replace(said, dish_words=(*said.dish_words, "chaat")), replace(wants, cuisine=None)
        left = _narrow(options, said, wants, eater)
    found = _by_restaurant(sorted(left.fitting, key=_ranking(said, wants, eater)))
    if found:
        message = f"Found {_dishes(len(left.fitting))} at {count(len(found), 'open restaurant')} in {user.city}."
        if len(found) > wants.limit:
            message += f" These are the best {wants.limit}."
        alternatives = []
    else:
        similar_shops = _similar(said.restaurant_asked, shop_names)
        message = _why_nothing(user.city, said, wants, eater, left, similar_shops)
        alternatives = _alternatives(options, said, wants, eater, left, similar_shops)
    if said.unknown:
        message += f" Not something the menus say: {', '.join(said.unknown)}."

    return SearchView(
        message=message,
        restaurants=found[: wants.limit],
        total_restaurants=len(found),
        total_dishes=len(left.fitting),
        filters=_describe(eater, said, wants),
        hidden=_what_was_left_out(left, wants, eater),
        alternatives=alternatives,
    )


def _with_limits_from(said: Reading, wants: Wants) -> Wants:
    return replace(
        wants,
        cuisine=wants.cuisine or said.cuisine,
        max_price=_tighter(min, wants.max_price, said.max_each, said.max_total),
        min_rating=_tighter(max, wants.min_rating, said.min_rating),
        max_eta_minutes=_tighter(min, wants.max_eta_minutes, said.max_eta),
        min_spice=_tighter(max, wants.min_spice, said.min_spice),
        max_spice=_tighter(min, wants.max_spice, said.max_spice),
        sort_by=wants.sort_by or said.sort_by,
    )


def _tighter[N: (int, float)](pick: Callable[[Iterable[N]], N], *limits: N | None) -> N | None:
    given = [limit for limit in limits if limit is not None]
    return pick(given) if given else None


def _narrow(options: list[Option], said: Reading, wants: Wants, eater: Eater) -> Narrowed:
    asked = [o for o in options if _is_asked_for(o, said, wants)]
    open_now = [o for o in asked if o.shop.is_open]
    safe = [o for o in open_now if not problems(o.dish.facts, eater)]
    return Narrowed(asked, open_now, safe, [o for o in safe if _broken_limit(o, wants) is None])


def _is_asked_for(option: Option, said: Reading, wants: Wants) -> bool:
    if said.not_sold or said.restaurant_asked or option.shop.cuisine in said.without_cuisines:
        return False
    if said.restaurants and option.shop.name not in said.restaurants:
        return False
    if wants.cuisine and option.shop.cuisine != wants.cuisine:
        return False
    if said.nonveg_wanted and option.dish.veg_type != "nonveg":
        return False
    names = names_of(option.dish.name, option.dish.veg_type)
    return set(said.dish_words) <= names and not _is_unwanted(names, said)


def _is_unwanted(names: set[str], said: Reading) -> bool:
    return any(names.issuperset(phrase.split()) for phrase in said.without)


def _broken_limit(option: Option, wants: Wants) -> str | None:
    dish = option.dish
    if wants.max_price is not None and dish.price > wants.max_price:
        return f"above ₹{wants.max_price:,}"
    if wants.max_eta_minutes is not None and option.eta > wants.max_eta_minutes:
        return f"takes longer than {wants.max_eta_minutes} minutes"
    if wants.min_rating is not None and option.shop.rating < wants.min_rating:
        return f"restaurant rated below {wants.min_rating:g}"
    if wants.min_spice is not None and dish.spice_level < wants.min_spice:
        return "not spicy enough"
    if wants.max_spice is not None and dish.spice_level > wants.max_spice:
        return "too spicy"
    return None


def _ranking(said: Reading, wants: Wants, eater: Eater) -> Callable[[Option], tuple[float, ...]]:
    asked_name = " ".join(said.dish_words)

    def key(option: Option) -> tuple[float, ...]:
        dish = option.dish
        first = {"price": dish.price, "eta": option.eta, "rating": -option.shop.rating, None: 0}[wants.sort_by]
        return (
            base_name(dish.name) != asked_name if asked_name else 0,  # "Masala Dosa" before "Mysore Masala Dosa"
            first if wants.sort_by in ("price", "eta") else 0,
            _other_nut(dish, eater),
            first,
            option.shop.cuisine == "Desserts",  # who asks for "jain food" does not mean a dessert
            -dish.rating,
            dish.price,
            option.eta,
        )

    return key


def _other_nut(dish: Dish, eater: Eater) -> bool:
    """Peanut dishes are allowed for someone who avoids tree nuts, but they should not be our first idea."""
    return ("tree_nut" in eater.avoid and "peanut" in dish.allergens) or (
        "peanut" in eater.avoid and "tree_nut" in dish.allergens
    )


def _by_restaurant(ranked: list[Option]) -> list[RestaurantHit]:
    """Restaurants in the order of their best dish."""
    groups: dict[str, list[Option]] = {}
    for option in ranked:
        groups.setdefault(option.shop.id, []).append(option)
    return [
        RestaurantHit(
            **restaurant_view(options[0].shop, options[0].km).model_dump(),
            matching_dishes=[dish_view(o) for o in options[:DISHES_PER_RESTAURANT]],
            more_dishes=max(0, len(options) - DISHES_PER_RESTAURANT),
        )
        for options in groups.values()
    ]


# ── When nothing matches ────────────────────────────────────────────────────


def _why_nothing(city: str, said: Reading, wants: Wants, eater: Eater, left: Narrowed, similar_shops: list[str]) -> str:
    what = _what(said, wants)
    if said.restaurant_asked:
        nearest = f" The closest names are {_join(similar_shops)}." if similar_shops else ""
        return f"There is no restaurant called {said.restaurant_asked.title()} in {city}.{nearest}"
    if said.restaurants and not left.open_now:
        shop, several = _join(said.restaurants), len(said.restaurants) > 1
        if not left.asked:
            return f"{shop} {'do' if several else 'does'} not sell {what}."
        return f"{shop} {'are' if several else 'is'} closed right now."
    if not left.asked and wants.cuisine and said.dish_words:
        return f"No {wants.cuisine} restaurant in {city} sells {what}."
    if not left.asked and len(said.dish_words) > 1 and not is_a_dish(said.dish_words):
        return f"No single dish in {city} is called {what}."
    if not left.asked:
        return f"No restaurant in {city} sells {what}."
    on_sale = f"{what[0].upper()}{what[1:]} is on sale in {city}"
    if not left.open_now:
        return f"{on_sale}, but only at {_join(sorted({o.shop.name for o in left.asked}))}, closed right now."
    if not left.safe:
        reasons = {problems(o.dish.facts, eater)[0].reason for o in left.open_now}
        return f"{on_sale}, but {f'it {reasons.pop()}' if len(reasons) == 1 else 'none of it fits this profile'}."
    cheapest = min(left.safe, key=lambda o: o.dish.price)
    fastest = min(left.safe, key=lambda o: o.eta)
    mildest = min(left.safe, key=lambda o: o.dish.spice_level)
    if wants.max_spice is not None and mildest.dish.spice_level > wants.max_spice:
        return f"Every {what} here is spicier than that. The mildest is {mildest.dish.spice_level} of 5."
    return (
        f"No {what} fits every limit. The cheapest is {cheapest.dish.name} at ₹{cheapest.dish.price}, "
        f"{cheapest.eta} minutes. The fastest is {fastest.dish.name} at ₹{fastest.dish.price}, {fastest.eta} minutes."
    )


def _alternatives(
    options: list[Option], said: Reading, wants: Wants, eater: Eater, left: Narrowed, similar_shops: list[str]
) -> list[DishHit]:
    """Up to three different dishes that keep every limit and come closest to what was asked for."""
    cuisines = {o.shop.cuisine for o in left.asked}
    allowed = [
        o
        for o in options
        if o.shop.is_open
        and not problems(o.dish.facts, eater)
        and _broken_limit(o, wants) is None
        and o.shop.cuisine not in said.without_cuisines
        and not _is_unwanted(names_of(o.dish.name, o.dish.veg_type), said)
    ]

    def closeness(option: Option) -> tuple[float, ...]:
        shared = len(set(said.dish_words) & names_of(option.dish.name, option.dish.veg_type))
        return (
            option.shop.name not in similar_shops,
            -shared,
            option.shop.cuisine not in cuisines,
            _other_nut(option.dish, eater),
            option.shop.cuisine == "Desserts",
            -option.dish.rating,
        )

    picked: dict[str, Option] = {}
    for option in sorted(allowed, key=closeness):
        picked.setdefault(base_name(option.dish.name), option)
    return [
        DishHit(
            **dish_view(o).model_dump(),
            restaurant_id=o.shop.id,
            restaurant_name=o.shop.name,
            cuisine=o.shop.cuisine,
        )
        for o in list(picked.values())[:3]
    ]


def _similar(asked: str | None, shop_names: Iterable[str]) -> list[str]:
    """Restaurants whose names look like the one asked for."""
    by_lower = {name.lower(): name for name in shop_names}
    return [by_lower[match] for match in get_close_matches((asked or "").lower(), by_lower, n=2, cutoff=0.55)]


# ── The whole city ──────────────────────────────────────────────────────────


async def nearby(db: AsyncSession, user: User, eater: Eater) -> NearbyView:
    """Every restaurant that delivers here, the open ones first, and the dishes this person can get from them."""
    shops: dict[str, tuple[ShopCard, list[Option]]] = {}
    for dish in await _dishes_in(db, user.city):
        option = option_for(dish, user)
        if option.shop.id not in shops:
            view = restaurant_view(option.shop, option.km).model_dump()
            nothing = ShopCard(**view, dishes_for_you=0, known_for=[], price_from=None, eta_from=None, eta_to=None)
            shops[option.shop.id] = nothing, []
        if not problems(dish.facts, eater):
            shops[option.shop.id][1].append(option)

    kinds: dict[str, list[str]] = {}  # by cuisine, best rated first
    for card, safe in shops.values():
        if not safe:
            continue
        best_first = list(dict.fromkeys(kind_of(o.dish.name) for o in sorted(safe, key=lambda o: -o.dish.rating)))
        card.dishes_for_you = len(safe)
        card.known_for = best_first[:KNOWN_FOR]
        card.price_from = min(o.dish.price for o in safe)
        card.eta_from, card.eta_to = min(o.eta for o in safe), max(o.eta for o in safe)
        if card.is_open:
            kinds.setdefault(card.cuisine, []).extend(best_first)

    # One of each cuisine in turn, so that the row does not start with five kinds of biryani.
    in_turn = zip_longest(*(dict.fromkeys(names) for names in kinds.values()))
    return NearbyView(
        restaurants=sorted(
            (card for card, _ in shops.values()),
            key=lambda card: (not card.is_open, not card.dishes_for_you, -card.rating, card.distance_km),
        ),
        dishes=[name for names in in_turn for name in names if name],
        filters=_rules_of(eater),
    )


# ── Menus ───────────────────────────────────────────────────────────────────


async def menu_options(db: AsyncSession, user: User, restaurant_id: str) -> list[Option]:
    wanted = restaurant_id.strip().upper()
    found = await db.scalars(
        select(Dish)
        .join(Dish.restaurant)
        .options(contains_eager(Dish.restaurant))
        .where(Dish.restaurant_id == wanted)
        .order_by(Dish.id)
    )
    options = [option_for(dish, user) for dish in found]
    if not options:
        raise Refusal(
            "NOT_FOUND", f"There is no restaurant {wanted[:20]}.", "Ids look like R001. Take them from a search."
        )
    return options


async def get_menu(db: AsyncSession, user: User, eater: Eater, restaurant_id: str) -> MenuView:
    options = await menu_options(db, user, restaurant_id)
    shop = options[0].shop
    dishes = []
    for option in options:
        reasons = [p.reason for p in problems(option.dish.facts, eater)]
        if not shop.is_open:
            reasons.append("the restaurant is closed")
        if shop.city != user.city:
            reasons.append(f"delivers in {shop.city} only")
        dishes.append(MenuDish(**dish_view(option).model_dump(), can_order=not reasons, blocked_by=reasons))
        if shop.city != user.city:
            dishes[-1].eta_minutes = None
    orderable = sum(d.can_order for d in dishes)
    message = f"{shop.name}: {orderable} of {len(dishes)} dishes fit this profile."
    if shop.city != user.city:
        message = f"{shop.name} delivers in {shop.city} only, and this user is in {user.city}."
    elif not shop.is_open:
        message = f"{shop.name} is closed and cannot take orders."
    return MenuView(message=message, restaurant=restaurant_view(shop, options[0].km), dishes=dishes)


async def orderable_now(db: AsyncSession, user: User, eater: Eater) -> list[Option]:
    options = [option_for(dish, user) for dish in await _dishes_in(db, user.city)]
    return [o for o in options if o.shop.is_open and not problems(o.dish.facts, eater)]


async def find_dish(db: AsyncSession, user: User, dish_id: str) -> Option:
    wanted = dish_id.strip().upper()
    dish = await db.scalar(
        select(Dish).join(Dish.restaurant).options(contains_eager(Dish.restaurant)).where(Dish.id == wanted)
    )
    if dish is None:
        raise Refusal(
            "NOT_FOUND", f"There is no dish {wanted[:20]}.", "Ids look like D0001. Take them from a menu or a search."
        )
    return option_for(dish, user)


# ── Small helpers ───────────────────────────────────────────────────────────


async def _dishes_in(db: AsyncSession, city: str) -> Iterable[Dish]:
    return await db.scalars(
        select(Dish).join(Dish.restaurant).options(contains_eager(Dish.restaurant)).where(Restaurant.city == city)
    )


def option_for(dish: Dish, user: User) -> Option:
    km = distance_km(dish.restaurant.lat, dish.restaurant.lng, user.lat, user.lng)
    return Option(dish, km, dish.prep_minutes + travel_minutes(km))


def restaurant_view(shop: Restaurant, km: float) -> RestaurantView:
    return RestaurantView(
        restaurant_id=shop.id,
        name=shop.name,
        cuisine=shop.cuisine,
        city=shop.city,
        rating=shop.rating,
        is_open=shop.is_open,
        usual_hours=shop.open_hours,
        distance_km=round(km, 1),
        about=about(shop.cuisine, shop.city),
    )


def dish_view(option: Option) -> DishView:
    dish = option.dish
    return DishView(
        dish_id=dish.id,
        name=dish.name,
        price=dish.price,
        veg_type=dish.veg_type,  # pyright: ignore[reportArgumentType]  (the column only holds these three)
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        prep_minutes=dish.prep_minutes,
        eta_minutes=option.eta,
        rating=dish.rating,
    )


def _what(said: Reading, wants: Wants) -> str:
    if said.dish_words or said.not_sold:
        return " ".join((*said.dish_words, " or ".join(said.not_sold))).strip()
    if said.restaurants and not wants.cuisine:
        return f"food from {_join(said.restaurants)}"
    if said.nonveg_wanted:
        return "non-vegetarian food"
    return f"{wants.cuisine} food" if wants.cuisine else "food"


def _rules_of(eater: Eater) -> list[str]:
    return [
        *([] if eater.diet == "nonveg" else [f"{DIET_LABELS[eater.diet]} only"]),
        *(f"no {allergen_label(a)}" for a in sorted(eater.avoid)),
        *(f"no {word} (checked by name, the menus do not label it)" for word in sorted(eater.avoid_other)),
    ]


def _describe(eater: Eater, said: Reading, wants: Wants) -> list[str]:
    parts = _rules_of(eater)
    parts += [f"without {word}" for word in sorted(said.without | said.without_cuisines)]
    parts += [f"named {' '.join(said.dish_words)}"] if said.dish_words else []
    parts += [f"from {_join(said.restaurants)}"] if said.restaurants else []
    parts += [wants.cuisine] if wants.cuisine else []
    parts += [f"up to ₹{wants.max_price:,}"] if wants.max_price is not None else []
    parts += [f"within {wants.max_eta_minutes} minutes"] if wants.max_eta_minutes is not None else []
    parts += [f"restaurant rated {wants.min_rating:g} or more"] if wants.min_rating is not None else []
    parts += [f"spice {wants.min_spice} or more"] if wants.min_spice is not None else []
    parts += [f"spice {wants.max_spice} or less"] if wants.max_spice is not None else []
    return parts


def _what_was_left_out(left: Narrowed, wants: Wants, eater: Eater) -> list[str]:
    unsafe = Counter(found[0].reason for o in left.open_now if (found := problems(o.dish.facts, eater)))
    unfit = Counter(broken for o in left.safe if (broken := _broken_limit(o, wants)))
    closed = Counter({"at a closed restaurant": len(left.asked) - len(left.open_now)})
    return [f"{_dishes(n)}: {why}" for group in (closed, unsafe, unfit) for why, n in group.most_common() if n]


def _dishes(number: int) -> str:
    return count(number, "dish", "dishes")


def _join(names: Iterable[str]) -> str:
    names = list(names)
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}" if names else ""
