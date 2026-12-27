"""What to suggest before anyone has typed: by the time of day, the weather outside, and what this person likes."""

from datetime import datetime
from typing import Literal

import httpx
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.commerce.catalog import orderable_now
from twiggy.commerce.orders import usual_dishes
from twiggy.db.models import User
from twiggy.domain.places import INDIA, PLACES, City
from twiggy.domain.safety import Eater
from twiggy.domain.words import base_name

Weather = Literal["rainy", "hot", "cool"]
PartOfDay = Literal["morning", "afternoon", "evening", "night"]

_FITS: dict[Weather | PartOfDay, tuple[str, ...]] = {
    "rainy": ("Pav Bhaji", "Vada Pav", "Schezwan Fried Rice", "Veg Manchurian", "Medu Vada"),
    "hot": ("Fruit Custard", "Bhel Puri", "Quinoa Salad", "Lemon Rice", "Rasmalai"),
    "cool": ("Dal Makhani", "Gulab Jamun", "Hyderabadi Chicken Biryani", "Aloo Paratha", "Rogan Josh"),
    "morning": ("Masala Dosa", "Idli Sambar", "Aloo Paratha", "Rava Upma"),
    "afternoon": ("Veg Dum Biryani", "Hyderabadi Chicken Biryani", "Chole Bhature", "Veg Thali", "Quinoa Salad"),
    "evening": ("Pani Puri", "Vada Pav", "Bhel Puri", "Veg Manchurian", "Sprouts Chaat"),
    "night": ("Kadai Paneer", "Butter Chicken", "Veg Hakka Noodles", "Gulab Jamun"),
}
"""Dish names from the menus. One that is not sold in the user's city, or not safe for them, is left out."""


class Suggestion(BaseModel):
    label: str
    prompt: str


class Suggestions(BaseModel):
    headline: str
    suggestions: list[Suggestion]


async def suggest(db: AsyncSession, user: User, eater: Eater, weather: Weather | None, now: datetime) -> Suggestions:
    part = _part_of_day(now.astimezone(INDIA).hour)
    ideas = [
        Suggestion(label=f"The usual: {u.name}", prompt=f"My usual {u.name} from {u.restaurant_name}")
        for u in await usual_dishes(db, user, eater)
        if u.can_order_now
    ][:1]
    options = await orderable_now(db, user, eater)
    on_sale = {base_name(option.dish.name) for option in options}
    fitting = [name for name in (*(_FITS[weather] if weather else ()), *_FITS[part]) if name.lower() in on_sale]
    best = sorted(options, key=lambda option: (-option.dish.rating, option.dish.name))
    fill = [base_name(option.dish.name).title() for option in best]  # for a diet that rules most of the list out
    taken = {base_name(idea.prompt.removeprefix("My usual ").split(" from ")[0]) for idea in ideas}
    for name in (*fitting, *fill):
        if len(ideas) < 4 and base_name(name) not in taken:
            taken.add(base_name(name))
            ideas.append(Suggestion(label=name, prompt=name))
    return Suggestions(headline=f"{(weather or 'good').title()} {part} in {user.city}", suggestions=ideas)


def _part_of_day(hour: int) -> PartOfDay:
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 16:
        return "afternoon"
    return "evening" if 16 <= hour < 21 else "night"


class WeatherReport:
    """Current weather from open-meteo.com, which needs no key. It is sent the city, never the user's address."""

    def __init__(self) -> None:
        self._seen: dict[City, tuple[datetime, Weather | None]] = {}

    async def now_in(self, city: City, now: datetime) -> Weather | None:
        if (seen := self._seen.get(city)) and (now - seen[0]).total_seconds() < 1800:
            return seen[1]
        weather = await self._ask(city)
        self._seen[city] = (now, weather)
        return weather

    async def _ask(self, city: City) -> Weather | None:
        lat, lng = PLACES[city].centre
        params = {"latitude": lat, "longitude": lng, "current": "temperature_2m,precipitation"}
        try:
            async with httpx.AsyncClient(timeout=2) as client:
                answer = await client.get("https://api.open-meteo.com/v1/forecast", params=params)
                current = answer.raise_for_status().json()["current"]
            rain, degrees = float(current["precipitation"]), float(current["temperature_2m"])
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            return None  # suggestions work without it
        if rain > 0:
            return "rainy"
        return "hot" if degrees >= 32 else "cool" if degrees <= 20 else None
