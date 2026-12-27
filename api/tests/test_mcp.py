"""The MCP server as other programs see it."""

import json
from contextlib import asynccontextmanager

import httpx2
import jsonschema
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import update

from tests.conftest import browser
from twiggy import tokens
from twiggy.commerce import catalog
from twiggy.db.models import AccessToken

LISTING = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
JSON_OR_EVENTS = {"Accept": "application/json, text/event-stream"}
CONTRACT = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@asynccontextmanager
async def official_client(app, token, mode="auto"):
    http = httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), headers={"Authorization": f"Bearer {token}"}, timeout=30
    )
    async with http, Client(streamable_http_client("http://localhost:3000/mcp", http_client=http), mode=mode) as client:
        yield client


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_a_whole_order_with_the_official_client(app, new_person, mode):
    """In today's protocol and in the older one with a handshake. Every answer keeps to its own output schema."""
    someone = await new_person("veg", ("peanut",))
    async with official_client(app, someone.token, mode) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

        async def use(name, **arguments):
            answer = await client.call_tool(name, arguments)
            assert not answer.is_error, answer
            jsonschema.validate(answer.structured_content, tools[name].output_schema)
            assert json.loads(answer.content[0].text) == answer.structured_content, "for clients that only read text"
            return answer.structured_content

        found = await use("search_restaurants", query="masala dosa", max_price=300)
        restaurant = found["restaurants"][0]
        await use("get_menu", restaurant_id=restaurant["restaurant_id"])
        dish_id = restaurant["matching_dishes"][0]["dish_id"]
        await use("add_to_cart", dish_id=dish_id)
        await use("update_cart_item", dish_id=dish_id, quantity=2)
        await use("view_cart")
        shown = await use("preview_order")
        order = await use("place_order", confirmation_id=shown["confirmation_id"])
        await use("track_order", order_id=order["order_id"])
        await use("get_order_history")
        cancelled = await use("cancel_order", order_id=order["order_id"])
        assert cancelled["status"] == "CANCELLED"


async def test_the_tools_say_what_they_take_and_what_they_return(app, new_person):
    someone = await new_person()
    async with official_client(app, someone.token) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert tools.keys() == CONTRACT | {"update_cart_item", "get_order_history"}
    for tool in tools.values():
        assert tool.description
        assert tool.output_schema["type"] == "object"
        assert {"ok", "message"} <= tool.output_schema["properties"].keys()
        assert '"null"' not in json.dumps(tool.input_schema), "some clients cannot handle a type that may be null"
    assert tools["place_order"].input_schema["required"] == ["confirmation_id"]
    commits = {name for name, tool in tools.items() if tool.annotations.destructive_hint}
    assert commits == {"place_order", "cancel_order"}, "clients ask the person before these"


# ── Who is calling ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up"}, {"Authorization": "Basic Zm9vOmJhcg=="}])
async def test_no_valid_token_no_tools(app, headers):
    refused = await browser(app).post("/mcp", json=LISTING, headers=headers | JSON_OR_EVENTS)
    assert refused.status_code == 401
    assert "resource_metadata=" in refused.headers["www-authenticate"], "this is how a client finds the sign-in"


async def test_a_token_stops_working_the_moment_it_is_revoked_or_expires(app, new_person):
    async def works(token) -> bool:
        headers = {"Authorization": f"Bearer {token}"} | JSON_OR_EVENTS
        return (await browser(app).post("/mcp", json=LISTING, headers=headers)).status_code == 200

    someone = await new_person()
    sessions = app.state.services.sessions
    async with sessions.begin() as db:
        revoked, _ = await tokens.issue(db, someone.user_id, "mcp")
        expired, row = await tokens.issue(db, someone.user_id, "mcp")
        cookie, _ = await tokens.issue(db, someone.user_id, "session")
    assert await works(revoked)
    assert await works(expired)
    assert not await works(cookie), "a browser's session is not an assistant's token"
    async with sessions.begin() as db:
        await tokens.revoke(db, revoked)
        await db.execute(update(AccessToken).where(AccessToken.id == row.id).values(expires_at=row.created_at))
    assert not await works(revoked)
    assert not await works(expired)


# ── What assistants get wrong ───────────────────────────────────────────────


async def test_a_refusal_has_a_code_a_sentence_and_a_next_step(new_person):
    someone = await new_person("veg", ("peanut",))
    _, refused = await someone.call("add_to_cart", dish_id="D2103")
    assert refused["ok"] is False
    assert refused["error"] == "ALLERGEN_CONFLICT"
    assert refused["message"] == "Lemon Rice contains peanut. The cart was not changed."
    assert "Choose another dish" in refused["next_step"]


async def test_small_slips_are_understood(new_person):
    someone = await new_person()
    await someone.use("search_restaurants", query=None, cuisine="", max_price="300", exclude_allergens="Peanuts, milk")
    cart = await someone.use("add_to_cart", dish_id="d2118", quantity=1.0, exclude_allergens=["Peanuts", "milk"])
    assert cart["order_rules"]["avoid"] == ["dairy", "peanut"]


async def test_other_names_for_our_arguments_are_understood(new_person):
    someone = await new_person()
    found = await someone.use("search_restaurants", q="masala dosa", price=300, max_eta=60, limit=20)
    assert found["restaurants"]
    cart = await someone.use("add_to_cart", item_id="D2118")
    assert cart["item_count"] == 1


async def test_an_argument_that_sounds_like_a_limit_is_not_dropped_in_silence(new_person):
    someone = await new_person()
    for name in ("no_allergens", "dietary", "price_max", "no_peanuts", "noNuts", "dairy_free", "deliveryTime", "eta"):
        assert await someone.refused("search_restaurants", **{name: "x"}) == "INVALID_INPUT", name
    for name in ("qty", "count", "portions", "note", "instructions"):
        assert await someone.refused("add_to_cart", dish_id="D2118", **{name: "3"}) == "INVALID_INPUT", name
    for name in ("id", "order", "orderId"):  # or this would be the latest order, whichever they meant
        assert await someone.refused("track_order", **{name: "ORD-22222222"}) == "INVALID_INPUT", name
    for lost in ({"tags": "no peanuts"}, {"user": "vegetarian"}, {"extra": ["Peanuts"]}, {"for": {"allergic": "soy"}}):
        assert await someone.refused("add_to_cart", dish_id="D2118", **lost) == "INVALID_INPUT", lost
    await someone.use("search_restaurants", reason="the user is hungry", metadata={}, session_id="1", timeout=30)


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("add_to_cart", {}),
        ("add_to_cart", {"dish_id": ["D2118"]}),
        ("search_restaurants", {"max_price": -5}),
        ("search_restaurants", {"min_spice": 9}),
        ("search_restaurants", {"query": "x" * 301}),
        ("search_restaurants", {"diet": "keto"}),
        ("update_cart_item", {"dish_id": "D2118"}),
        ("update_cart_item", {"dish_id": "D2118", "swap_for_dish_id": "D2106", "quantity": 0}),
        ("add_to_cart", {"dish_id": "D2118\0"}),
        ("add_to_cart", {"dish_id": "D2118", "restaurant_id": "R\0"}),
    ],
)
async def test_bad_arguments_get_a_sentence(new_person, tool, arguments):
    someone = await new_person()
    ok, refused = await someone.call(tool, **arguments)
    assert (ok, refused["error"]) == (False, "INVALID_INPUT")
    assert "none" not in refused["message"].lower()
    assert "sql" not in refused["message"].lower()


async def test_an_assistant_in_a_web_page_may_call_us(app, new_person):
    page = browser(app, Origin="https://inspector.example")
    asked = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,mcp-new-header"}
    assert (await page.options("/mcp", headers=asked)).headers["access-control-allow-origin"] == "*"
    refused = await page.post("/mcp", json=LISTING, headers=JSON_OR_EVENTS)
    assert refused.status_code == 401
    assert "WWW-Authenticate" in refused.headers["access-control-expose-headers"], "or it never finds the sign-in"


async def test_an_unknown_tool(new_person):
    someone = await new_person()
    assert await someone.refused("place_order_without_asking") == "NOT_FOUND"


async def test_our_own_bugs_do_not_leak(new_person, monkeypatch, caplog):
    async def broken(*_):
        raise RuntimeError("password=hunter2")

    monkeypatch.setattr(catalog, "get_menu", broken)
    someone = await new_person()
    _, refused = await someone.call("get_menu", restaurant_id="R001")
    assert refused["error"] == "INTERNAL"
    assert "hunter2" not in json.dumps(refused)
    assert refused["message"].split()[-1].strip(".") in caplog.text, "the reference finds the bug in the log"


async def test_the_user_can_read_what_assistants_did(new_person):
    someone = await new_person()
    await someone.use("add_to_cart", dish_id="D2118")
    await someone.refused("add_to_cart", dish_id="D2121")
    calls = (await (await someone.in_the_app()).get("/api/activity")).json()["calls"]
    assert [(call["tool"], call["ok"], call["error"]) for call in calls] == [
        ("add_to_cart", False, "DIET_CONFLICT"),
        ("add_to_cart", True, None),
    ]
