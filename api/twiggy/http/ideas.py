"""Suggestions for an empty chat."""

from fastapi import APIRouter

from twiggy.commerce.cart import open_cart
from twiggy.commerce.ideas import Suggestions, WeatherReport, suggest
from twiggy.domain.places import parse_city
from twiggy.http.common import Shopper, Twiggy

router = APIRouter(prefix="/api")
_weather = WeatherReport()


@router.get("/suggestions")
async def suggestions(user: Shopper, twiggy: Twiggy) -> Suggestions:
    city = parse_city(user.city)
    weather = await _weather.now_in(city, twiggy.now()) if city else None
    async with twiggy.sessions() as db:
        cart = await open_cart(db, user.id)
        return await suggest(db, cart.user, cart.eater, weather, twiggy.now())
