"""A ready-made person for "Try the demo", with a few weeks of orders behind them.

The past orders go through the real cart and checkout with an earlier clock, so they are ordinary orders.
"""

from datetime import datetime, time, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.commerce import cart, checkout
from twiggy.commerce.cart import NO_LIMITS
from twiggy.commerce.views import PreviewView
from twiggy.db.models import User
from twiggy.domain.places import INDIA
from twiggy.people import create_user
from twiggy.settings import Settings

_MASALA_DOSA = ("D2101", 1)  # Sweet Corner 85
_KADAI_PANEER = ("D1216", 2)  # Chaat House 49
_PAV_BHAJI, _PANI_PURI = ("D2716", 1), ("D2721", 1)  # Urban Junction 109

_PAST_ORDERS = [
    (24, time(9, 10), [_MASALA_DOSA]),
    (17, time(20, 40), [_KADAI_PANEER]),
    (12, time(9, 25), [_MASALA_DOSA]),
    (9, time(17, 5), [_PAV_BHAJI, _PANI_PURI]),
    (5, time(8, 50), [_MASALA_DOSA]),
    (2, time(20, 15), [_KADAI_PANEER]),
]
"""How many days ago, and at what time in India."""


async def create_demo_user(db: AsyncSession, settings: Settings, now: datetime) -> User:
    user = await create_user(
        db,
        kind="demo",
        name="Asha",
        diet="veg",
        allergens=["peanut"],
        city="Bengaluru",
        area="Indiranagar",
        budget=500,
    )
    today = now.astimezone(INDIA).date()
    for days_ago, at, dishes in _PAST_ORDERS:
        then = datetime.combine(today - timedelta(days=days_ago), at, INDIA)
        for dish_id, quantity in dishes:
            await cart.add(db, user.id, dish_id, quantity)
        shown = await checkout.preview(db, user.id, NO_LIMITS, settings, then)
        assert isinstance(shown, PreviewView), shown
        await checkout.place(db, user.id, shown.confirmation_id, settings, then)
    return user
