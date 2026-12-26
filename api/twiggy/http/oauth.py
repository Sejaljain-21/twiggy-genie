"""Letting an assistant in: the doors it knocks on, and the page where the user decides."""

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Request
from mcp.server.auth.routes import create_auth_routes
from mcp.server.auth.settings import ClientRegistrationOptions
from pydantic import AnyHttpUrl, BaseModel
from starlette.middleware import Middleware
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from twiggy import oauth
from twiggy.http.common import Services, SignedIn, Twiggy, caller_address

router = APIRouter(prefix="/api/oauth/requests")


class Answer(BaseModel):
    allow: bool


class GoTo(BaseModel):
    redirect_to: str


@router.get("/{request_id}")
async def question(request_id: str, user: SignedIn, twiggy: Twiggy) -> dict[str, Any]:
    async with twiggy.sessions.begin() as db:
        return asdict(await oauth.question(db, request_id))


@router.post("/{request_id}")
async def answer(request_id: str, answer: Answer, user: SignedIn, twiggy: Twiggy) -> GoTo:
    async with twiggy.sessions.begin() as db:
        return GoTo(redirect_to=await oauth.answer(db, request_id, user, answer.allow))


# ── The doors: /register, /authorize, /token and their description ──────────


def doors(twiggy: Services) -> list[Route]:
    routes = create_auth_routes(
        oauth.SignIn(twiggy.sessions, twiggy.settings),
        issuer_url=AnyHttpUrl(twiggy.settings.public_url),
        client_registration_options=ClientRegistrationOptions(enabled=True),
    )
    # They are open to everyone, and what they are told is stored.
    limit = [Middleware(_Limited, twiggy)]
    return [Route(r.path, r.app, methods=r.methods, middleware=limit, max_body_size=8_000) for r in routes]


class _Limited:
    def __init__(self, app: ASGIApp, twiggy: Services) -> None:
        self.app, self.twiggy = app, twiggy

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.twiggy.limits.assistants.hit(caller_address(Request(scope), self.twiggy))
        await self.app(scope, receive, send)
