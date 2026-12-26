"""What every route needs: the services, who is calling, and one shape for errors."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, model_validator
from sqlalchemy.exc import DataError
from starlette.exceptions import HTTPException

from twiggy.db.changes import Changes
from twiggy.db.engine import Sessions
from twiggy.db.models import User
from twiggy.domain.errors import CANNOT_BE_STORED, Refusal, http_status, what_is_wrong
from twiggy.domain.lost_wishes import refuse_lost_wishes
from twiggy.limits import RateLimit
from twiggy.settings import Settings
from twiggy.tokens import Kind, verify

SESSION_COOKIE = "twiggy_session"
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RateLimits:
    log_in: RateLimit = field(default_factory=lambda: RateLimit("attempts to log in", 10, 15 * 60))
    sign_up: RateLimit = field(default_factory=lambda: RateLimit("new accounts", 20, 60 * 60))
    eval_token: RateLimit = field(default_factory=lambda: RateLimit("test tokens", 120, 60))
    chat: RateLimit = field(default_factory=lambda: RateLimit("messages", 30, 60))
    group: RateLimit = field(default_factory=lambda: RateLimit("changes", 120, 60))
    assistants: RateLimit = field(default_factory=lambda: RateLimit("attempts to connect", 300, 10 * 60))


@dataclass(frozen=True)
class Services:
    settings: Settings
    sessions: Sessions
    changes: Changes
    now: Callable[[], datetime]
    limits: RateLimits = field(default_factory=RateLimits)


def _services(request: Request) -> Services:
    return request.app.state.services


Twiggy = Annotated[Services, Depends(_services)]


class Wish(BaseModel):
    """A form or a filter with food rules, prices or numbers in it. What we would ignore in it is refused instead."""

    @model_validator(mode="before")
    @classmethod
    def _nothing_is_lost(cls, sent: object) -> object:
        if isinstance(sent, dict):
            refuse_lost_wishes(sent, cls.model_fields)
        return sent


# ── Who is calling ──────────────────────────────────────────────────────────


def from_our_own_pages(request: Request) -> None:
    """A browser sends the cookie along when another site's page calls us. It also says which site that page is on."""
    where = request.headers.get("sec-fetch-site", "none")
    if request.method not in ("GET", "HEAD") and where not in ("same-origin", "none"):
        raise Refusal("FORBIDDEN", "This has to be done from the Twiggy app itself.")


async def _signed_in(request: Request, twiggy: Twiggy) -> User:
    """A person in the web app. Settings and tokens are theirs alone: no token opens these."""
    from_our_own_pages(request)
    return await _user_for(twiggy, request.cookies.get(SESSION_COOKIE), ("session",))


async def shopper(request: Request, twiggy: Twiggy) -> User:
    """A person in the web app, or a script with a test token. Assistants shop through /mcp and nowhere else."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer":
        return await _user_for(twiggy, token.strip(), ("eval",))
    return await _signed_in(request, twiggy)


async def _user_for(twiggy: Services, secret: str | None, kinds: tuple[Kind, ...]) -> User:
    if secret:
        async with twiggy.sessions.begin() as db:
            if caller := await verify(db, secret, kinds):
                return caller.user
    raise Refusal("UNAUTHORIZED", "Please log in first.")


SignedIn = Annotated[User, Depends(_signed_in)]
Shopper = Annotated[User, Depends(shopper)]


def caller_address(request: Request, twiggy: Twiggy) -> str:
    """Each trusted proxy adds one address at the end of X-Forwarded-For. Anything before those can be made up."""
    hops = twiggy.settings.proxy_hops
    seen = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
    if hops and len(seen) >= hops:
        return seen[-hops]
    return request.client.host if request.client else "unknown"


CallerAddress = Annotated[str, Depends(caller_address)]


def _do_not_buffer(response: Response) -> None:
    """Next.js compresses what it forwards, and that would hold events back until a block is full."""
    response.headers["Cache-Control"] = "no-transform"


Unbuffered = Depends(_do_not_buffer)


# ── Errors ──────────────────────────────────────────────────────────────────


def handle_errors(app: FastAPI) -> None:
    @app.exception_handler(Refusal)
    async def refused(_: Request, refusal: Refusal) -> JSONResponse:
        headers = {"Retry-After": str(refusal.details["retry_after_seconds"])} if refusal.code == "RATE_LIMITED" else {}
        return _error(http_status(refusal.code), refusal.code, refusal.message, refusal.details, headers)

    @app.exception_handler(RequestValidationError)
    async def not_understood(_: Request, error: RequestValidationError) -> JSONResponse:
        message = what_is_wrong(error.errors()[0])
        return _error(400, "INVALID_INPUT", message[0].upper() + message[1:])

    @app.exception_handler(HTTPException)
    async def not_readable(_: Request, error: HTTPException) -> JSONResponse:
        """FastAPI gives up on a body like 60,000 brackets before anything of ours sees it."""
        return _error(error.status_code, "INVALID_INPUT", f"{error.detail}.", headers=dict(error.headers or {}))

    @app.exception_handler(DataError)
    @app.exception_handler(UnicodeEncodeError)
    async def not_storable(_: Request, error: Exception) -> JSONResponse:
        return _error(400, "INVALID_INPUT", CANNOT_BE_STORED)

    @app.exception_handler(Exception)
    async def broken(request: Request, error: Exception) -> JSONResponse:
        log.error("%s %s failed", request.method, request.url.path, exc_info=error)
        return _error(500, "INTERNAL", "Something went wrong on our side. Please try again.")


def _error(
    status: int, code: str, message: str, details: dict[str, Any] | None = None, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse({"error": code, "message": message, **(details or {})}, status, headers)
