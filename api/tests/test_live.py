"""Screens that stay current by themselves."""

import asyncio
from contextlib import ExitStack

import pytest
from starlette.requests import Request

from twiggy import tokens
from twiggy.db.models import User
from twiggy.http.shop import MOST_SCREENS, live


async def open_screen(app, someone):
    async with app.state.services.sessions() as db:
        user = await db.get(User, someone.user_id)
    headers = [(b"authorization", f"Bearer {someone.token}".encode())]
    return live(Request({"type": "http", "method": "GET", "headers": headers}), user, app.state.services)


async def test_every_change_reaches_an_open_screen(app, new_person, clock):
    someone = await new_person()
    screen = await open_screen(app, someone)

    async def next_state():
        event = await asyncio.wait_for(anext(screen), 5)
        return event.data

    assert (await next_state()).cart.items == []
    await someone.use("add_to_cart", dish_id="D2118")  # by an assistant, not by this screen
    assert [item.dish_id for item in (await next_state()).cart.items] == ["D2118"]

    order = await someone.order()
    state = await next_state()
    while not state.orders:  # the preview and the order may arrive as one change or as two
        state = await next_state()
    assert (state.orders[0].order_id, state.orders[0].status) == (order["order_id"], "PLACED")
    clock.advance(seconds=9.9)  # the kitchen accepts after ten seconds, and nobody has to touch anything
    assert (await next_state()).orders[0].status == "ACCEPTED"
    await screen.aclose()


async def test_a_screen_stops_when_its_person_logs_out(app, new_person):
    someone = await new_person()
    screen = await open_screen(app, someone)
    await anext(screen)
    async with app.state.services.sessions.begin() as db:
        await tokens.revoke(db, someone.token)
        other, _ = await tokens.issue(db, someone.user_id, "eval")
    someone.web.headers["Authorization"] = f"Bearer {other}"
    await someone.use("add_to_cart", dish_id="D2118")
    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(anext(screen), 5)


async def test_one_person_cannot_hold_every_connection(app, new_person):
    someone, changes = await new_person(), app.state.services.changes
    with ExitStack() as screens:
        for _ in range(MOST_SCREENS):
            screens.enter_context(changes.watch(someone.user_id))
        refused = await someone.web.get("/api/live")
        assert (refused.status_code, refused.json()["error"]) == (429, "RATE_LIMITED")
    assert changes.screens(someone.user_id) == 0


async def test_nobody_is_told_about_other_people(app, new_person):
    anu, ben, services = await new_person(), await new_person(), app.state.services
    with services.changes.watch(ben.user_id) as told:
        await anu.use("add_to_cart", dish_id="D2118")
        await asyncio.sleep(0.3)
        assert not told.is_set()
        await ben.use("add_to_cart", dish_id="D2118")
        await asyncio.wait_for(told.wait(), 5)


async def test_a_refused_change_is_not_announced(app, new_person):
    someone, services = await new_person(), app.state.services
    with services.changes.watch(someone.user_id) as told:
        await someone.refused("add_to_cart", dish_id="D2121")
        await asyncio.sleep(0.3)
        assert not told.is_set()
