"""Group orders. The owner starts and stops one; friends come in through the link, without an account."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Response
from pydantic import BaseModel, Field

from twiggy.commerce import groups
from twiggy.commerce.cart import open_cart
from twiggy.commerce.views import GroupPage, GroupView
from twiggy.http.common import CallerAddress, SignedIn, Twiggy, Wish

router = APIRouter(prefix="/api/group")
GuestSecret = Annotated[str | None, Cookie(alias="twiggy_guest")]


@router.post("")
async def start(user: SignedIn, twiggy: Twiggy) -> GroupView | None:
    async with twiggy.sessions.begin() as db:
        await groups.start(db, user.id, twiggy.now())
        return await groups.group_of(db, await open_cart(db, user.id), twiggy.settings, twiggy.now())


@router.delete("", status_code=204)
async def stop(user: SignedIn, twiggy: Twiggy) -> None:
    async with twiggy.sessions.begin() as db:
        await groups.stop(db, user.id, twiggy.now())


class Joining(Wish):
    name: str = Field(min_length=1, max_length=40)
    diet: str
    allergens: list[str] = Field(default=[], max_length=30)


class GuestQuantity(BaseModel):
    quantity: int = Field(ge=0, le=10)


@router.get("/{code}")
async def see(code: str, twiggy: Twiggy, secret: GuestSecret = None) -> GroupPage:
    async with twiggy.sessions() as db:
        return await groups.page(db, code, secret, twiggy.now())


@router.post("/{code}/join")
async def join(code: str, form: Joining, response: Response, twiggy: Twiggy, address: CallerAddress) -> GroupPage:
    twiggy.limits.group.hit(address)
    async with twiggy.sessions.begin() as db:
        secret = await groups.join(db, code, form.name, form.diet, form.allergens, twiggy.now())
        page = await groups.page(db, code, secret, twiggy.now())
    response.set_cookie(
        "twiggy_guest",
        secret,
        max_age=int(groups.OPEN_FOR.total_seconds()),
        path=f"/api/group/{code}",
        httponly=True,
        samesite="lax",
        secure=twiggy.settings.public_url.startswith("https"),
    )
    return page


@router.put("/{code}/items/{dish_id}")
async def set_dish(
    code: str, dish_id: str, item: GuestQuantity, twiggy: Twiggy, address: CallerAddress, secret: GuestSecret = None
) -> GroupPage:
    twiggy.limits.group.hit(address)
    async with twiggy.sessions.begin() as db:
        await groups.set_dish(db, code, secret, dish_id, item.quantity, twiggy.now())
        return await groups.page(db, code, secret, twiggy.now())
