"""One real app on a real Postgres for the whole run.

Every test makes its own people, so tests cannot get in each other's way.
"""

import json
import os
import secrets
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import asyncpg
import httpx
import pytest
from fastapi import FastAPI

from twiggy import tokens
from twiggy.app import create_app
from twiggy.db.engine import start_private_postgres
from twiggy.people import create_user
from twiggy.settings import REPO, Settings


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
async def database_url() -> AsyncIterator[str]:
    """A new database, dropped at the end. Set TEST_DATABASE_URL to use your own server."""
    server = os.environ.get("TEST_DATABASE_URL") or start_private_postgres(REPO / ".data" / "postgres")
    name = f"twiggy_test_{secrets.token_hex(4)}"
    admin = await asyncpg.connect(server)
    await admin.execute(f"create database {name}")
    yield urlsplit(server)._replace(path=f"/{name}").geturl()
    await admin.execute(f"drop database {name} with (force)")
    await admin.close()


class Clock:
    """The time as the app sees it. It only moves forward, like the real one."""

    ahead = timedelta()

    def __call__(self) -> datetime:
        return datetime.now(UTC) + self.ahead

    def advance(self, **by: float) -> None:
        self.ahead += timedelta(**by)


@pytest.fixture(scope="session")
def clock() -> Clock:
    return Clock()


@pytest.fixture(scope="session")
def settings(database_url: str) -> Settings:
    # Nothing from the developer's .env: a test run must not spend money on a model.
    return Settings(_env_file=None, database_url=database_url, genie_model="rules", sim_speed=1)  # pyright: ignore[reportCallIssue]


@pytest.fixture(scope="session")
async def app(settings: Settings, clock: Clock) -> AsyncIterator[FastAPI]:
    app = create_app(settings, clock)
    async with app.router.lifespan_context(app):
        yield app


# ── People ──────────────────────────────────────────────────────────────────


@dataclass
class Reply:
    """What Genie answered in one turn."""

    text: str
    card: dict[str, Any] | None
    tools: list[dict[str, Any]]
    done: dict[str, Any]

    @property
    def called(self) -> list[str]:
        return [tool["tool"] for tool in self.tools]


class Shopper:
    """Someone with a token of their own, who can use the tools, the web API and the chat."""

    def __init__(self, app: FastAPI, user_id: UUID, token: str) -> None:
        self.app, self.user_id, self.token = app, user_id, token
        self.web = browser(app, Authorization=f"Bearer {token}")
        self.chat_id: str | None = None

    async def call(self, tool: str, **args: object) -> tuple[bool, dict[str, Any]]:
        """One MCP tool call, as it goes over the wire."""
        params = {"name": tool, "arguments": args}
        response = await self.web.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params},
            headers={"Accept": "application/json, text/event-stream"},
        )
        result = response.json()["result"]
        refused = result.get("isError", False)
        return not refused, result.get("structuredContent") or json.loads(result["content"][0]["text"])

    async def use(self, tool: str, **args: object) -> dict[str, Any]:
        """A tool call that has to work."""
        ok, body = await self.call(tool, **args)
        assert ok, f"{tool}({args}) was refused: {body}"
        return body

    async def refused(self, tool: str, **args: object) -> str:
        """The error code of a tool call that has to be refused."""
        ok, body = await self.call(tool, **args)
        assert not ok, f"{tool}({args}) should have been refused: {body}"
        return body["error"]

    async def fill_cart(self, **quantities: int) -> dict[str, Any]:
        for dish_id, quantity in quantities.items():
            await self.use("add_to_cart", dish_id=dish_id, quantity=quantity)
        return await self.cart()

    async def cart(self) -> dict[str, int]:
        """{"D2114": 2}, which is what most tests want to know."""
        cart = await self.use("view_cart")
        return {item["dish_id"]: item["quantity"] for item in cart["items"]}

    async def orders(self) -> list[dict[str, Any]]:
        return (await self.use("get_order_history", limit=20))["orders"]

    async def order(self) -> dict[str, Any]:
        """Orders what is in the cart, with as many yeses as it takes."""
        while True:
            shown = await self.use("preview_order")
            ok, body = await self.call("place_order", confirmation_id=shown["confirmation_id"])
            if ok:
                return body
            assert body["error"] == "SECOND_CONFIRMATION_REQUIRED", body

    async def in_the_app(self) -> httpx.AsyncClient:
        """Their own browser, logged in. Some things are not open to assistants."""
        async with self.app.state.services.sessions.begin() as db:
            session, _ = await tokens.issue(db, self.user_id, "session")
        return browser(self.app, Cookie=f"twiggy_session={session}")

    async def change_profile(self, **changes: object) -> None:
        response = await (await self.in_the_app()).patch("/api/me", json=changes)
        assert response.status_code == 200, response.text

    async def say(self, text: str = "", **more: object) -> Reply:
        """One message to Genie, and everything that came back."""
        if self.chat_id is None:
            self.chat_id = (await self.web.get("/api/chat")).json()["chat_id"]
        response = await self.web.post("/api/chat", json={"chat_id": self.chat_id, "text": text, **more})
        assert response.status_code == 200, response.text
        done = next(data for name, data in events_in(response.text) if name == "done")
        message = done["message"]
        return Reply(message["text"], message["card"], message["tools"], done)


def events_in(stream: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for block in stream.replace("\r\n", "\n").split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n") if ": " in line and line[0] != ":")
        if "data" in fields:
            events.append((fields.get("event", "message"), json.loads(fields["data"])))
    return events


def browser(app: FastAPI, **headers: str) -> httpx.AsyncClient:
    """Each has an address of its own, because some limits count by address."""
    address = ".".join(str(secrets.randbelow(256)) for _ in range(4))
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app, client=(address, 1)),
        base_url="http://localhost:3000",
        headers=headers,
        timeout=60,
    )


@pytest.fixture
def new_person(app: FastAPI):
    async def make(
        diet: str = "veg", allergens: tuple[str, ...] = (), city: str = "Bengaluru", budget: int | None = None
    ) -> Shopper:
        async with app.state.services.sessions.begin() as db:
            user = await create_user(db, "sandbox", "Test", diet, allergens, city, budget)
            token, _ = await tokens.issue(db, user.id, "eval")
        return Shopper(app, user.id, token)

    return make


# ── The dataset, read by the tests themselves ───────────────────────────────


@pytest.fixture(scope="session")
def restaurants() -> dict[str, dict[str, Any]]:
    return {shop["id"]: shop for shop in _load("restaurants.json")}


@pytest.fixture(scope="session")
def dishes() -> dict[str, dict[str, Any]]:
    return {dish["id"]: dish for dish in _load("dishes.json")}


def _load(name: str) -> list[dict[str, Any]]:
    return json.loads(Path(REPO / "data" / name).read_text(encoding="utf-8"))
