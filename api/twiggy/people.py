"""People and what they eat."""

from collections.abc import Iterable, Mapping
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.db.changes import announce
from twiggy.db.models import Cart, User
from twiggy.domain.errors import Refusal
from twiggy.domain.labels import safe_label
from twiggy.domain.places import CITIES, City, locate, parse_city
from twiggy.domain.safety import DIETS, DietReading, parse_allergens, parse_diet


def need_diet(written: str) -> DietReading:
    """Never guesses. A wrong guess would serve someone food they do not eat."""
    reading = parse_diet(written)
    if reading is None:
        raise Refusal("INVALID_INPUT", f"The diet has to be one of: {', '.join(DIETS)}, vegan.", allowed=list(DIETS))
    return reading


def need_city(written: str) -> City:
    city = parse_city(written)
    if city is None:
        raise Refusal("INVALID_INPUT", f"Twiggy delivers in {', '.join(CITIES)}.", allowed=list(CITIES))
    return city


async def create_user(
    db: AsyncSession,
    kind: str,
    name: str,
    diet: str,
    allergens: str | Iterable[str],
    city: str,
    budget: int | None = None,
    area: str | None = None,
    address: str | None = None,
    email: str | None = None,
    password_hash: str | None = None,
) -> User:
    user = User(kind=kind, name=_name(name), email=email, password_hash=password_hash, budget=budget)
    _set_food(user, diet, allergens)
    _set_address(user, need_city(city), area, address)
    db.add(user)
    await db.flush()
    db.add(Cart(user_id=user.id))
    await db.flush()
    return user


async def change_profile(db: AsyncSession, user_id: UUID, changes: Mapping[str, object]) -> User:
    """Applies the fields that were sent. Also makes every open preview worthless, since it was judged by the old
    profile and shows the old address."""
    cart = (await db.scalars(select(Cart).where(Cart.user_id == user_id).with_for_update())).one()
    user = (await db.scalars(select(User).where(User.id == user_id).execution_options(populate_existing=True))).one()
    if "name" in changes:
        user.name = _name(str(changes["name"]))
    if "budget" in changes:
        user.budget = changes["budget"]  # pyright: ignore[reportAttributeAccessIssue]  (checked by the request model)
    if "diet" in changes or "allergens" in changes:
        allergens = changes.get("allergens", [*user.avoid, *user.avoid_other])
        _set_food(user, str(changes.get("diet", user.diet)), allergens)  # pyright: ignore[reportArgumentType]
    if {"city", "area", "address"} & changes.keys():
        city = need_city(str(changes.get("city", user.city)))
        area = changes.get("area", user.area)
        _set_address(user, city, str(area or ""), str(changes.get("address", user.address) or ""))
    cart.version += 1
    await announce(db, user_id)
    return user


def _set_food(user: User, diet: str, allergens: str | Iterable[str]) -> None:
    eats, avoids = need_diet(diet), parse_allergens(allergens)
    user.diet = eats.diet
    user.avoid = sorted(eats.avoid | avoids.known)
    user.avoid_other = sorted(avoids.other)


def _set_address(user: User, city: City, area: str | None, address: str | None) -> None:
    place = locate(city, area)
    user.city, user.area, user.lat, user.lng = city, place.area, place.lat, place.lng
    user.address = safe_label(address or "", "", 120)


def _name(written: str) -> str:
    return safe_label(written, "Friend", 40)
