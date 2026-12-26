"""Genie's way into the shop: the same MCP endpoint every other assistant uses.

There is no shortcut. Genie gets a ten-minute token of the user it works for, so it can do exactly what any assistant
could do for them, and its calls appear in the same activity list.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp_types import TextContent, Tool
from starlette.types import ASGIApp

from twiggy.db.engine import Sessions
from twiggy.tokens import issue, revoke


@dataclass(frozen=True)
class Result:
    ok: bool
    body: dict[str, Any]

    @property
    def error(self) -> str:
        return self.body.get("error", "")

    @property
    def message(self) -> str:
        return self.body.get("message", "")


class Shop:
    def __init__(self, client: Client) -> None:
        self._client = client

    async def tools(self) -> list[Tool]:
        return (await self._client.list_tools()).tools

    async def call(self, tool: str, args: dict[str, Any]) -> Result:
        answer = await self._client.call_tool(tool, args)
        if answer.structured_content is not None and not answer.is_error:
            return Result(True, answer.structured_content)
        first = answer.content[0]
        assert isinstance(first, TextContent)
        return Result(not answer.is_error, json.loads(first.text))


@asynccontextmanager
async def open_shop(mcp_app: ASGIApp, sessions: Sessions, user_id: UUID) -> AsyncIterator[Shop]:
    async with sessions.begin() as db:
        token, _ = await issue(db, user_id, "genie", "Genie")
    http = httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=mcp_app), headers={"Authorization": f"Bearer {token}"}, timeout=30
    )
    try:
        async with http, Client(streamable_http_client("http://twiggy/mcp", http_client=http)) as client:
            yield Shop(client)
    finally:
        async with sessions.begin() as db:
            await revoke(db, token)
