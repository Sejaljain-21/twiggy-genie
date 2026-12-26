"""Puts the pieces together. Run it with:  uv run uvicorn twiggy.app:app"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from sqlalchemy import delete, exists, text
from sqlalchemy.exc import SQLAlchemyError

from twiggy.db.changes import Changes
from twiggy.db.engine import Sessions, open_database, sessions_for
from twiggy.db.models import AccessToken, Confirmation, OAuthClient, OAuthRequest, User
from twiggy.db.seed import seed
from twiggy.genie.service import Genie
from twiggy.http import accounts, chat, groups, ideas, oauth, shop
from twiggy.http.common import Services, Twiggy, handle_errors
from twiggy.settings import Settings
from twiggy.tools.server import build_mcp_server

log = logging.getLogger("twiggy")
MOST_BYTES = 64 * 1024
"""In one request. The longest thing anyone sends is a chat message."""


def create_app(settings: Settings | None = None, now: Callable[[], datetime] | None = None) -> FastAPI:
    settings = settings or Settings()
    now = now or (lambda: datetime.now(UTC))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = await open_database(settings)
        sessions = sessions_for(engine)
        async with sessions.begin() as db:
            await seed(db, settings.data_dir)
        changes = Changes(engine)
        services = app.state.services = Services(settings, sessions, changes, now)

        app.router.routes.extend(oauth.doors(services))
        mcp, mcp_app = build_mcp_server(sessions, settings, now)
        app.mount("/", mcp_app)  # last, so it only sees /mcp and what no other route claims
        genie = app.state.genie = Genie(settings, sessions, mcp_app, now)
        await genie.learn_restaurant_names()

        async with mcp.session_manager.run(), _running(changes.listen(), _clean_up_daily(sessions)):
            yield
            await genie.finish()
        await engine.dispose()

    app = FastAPI(
        title="Twiggy",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        max_body_size=MOST_BYTES,
    )
    handle_errors(app)
    for routes in (accounts, oauth, shop, chat, groups, ideas):
        app.include_router(routes.router)

    @app.get("/api/health")
    async def health(twiggy: Twiggy) -> dict[str, bool]:
        async with twiggy.sessions() as db:
            await db.execute(text("select 1"))
        return {"ok": True}

    return app


@asynccontextmanager
async def _running(*jobs) -> AsyncIterator[None]:
    """Background jobs that stop when the server does."""
    tasks = [asyncio.create_task(job) for job in jobs]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task


async def _clean_up_daily(sessions: Sessions) -> None:
    """Test and demo people go after two weeks with everything that is theirs, and assistants nobody uses after two
    months, when their last token has run out."""
    while True:
        try:
            await _clean_up(sessions, datetime.now(UTC))
        except (OSError, SQLAlchemyError):
            log.exception("cleaning up failed, trying again tomorrow")
        await asyncio.sleep(24 * 60 * 60)


async def _clean_up(sessions: Sessions, today: datetime) -> None:
    async with sessions.begin() as db:
        await db.execute(delete(User).where(User.kind != "person", User.created_at < today - timedelta(days=14)))
        await db.execute(delete(AccessToken).where(AccessToken.expires_at < today))
        await db.execute(delete(Confirmation).where(Confirmation.state != "used", Confirmation.expires_at < today))
        await db.execute(delete(OAuthRequest).where(OAuthRequest.expires_at < today))
        unused = ~exists().where(AccessToken.client_id == OAuthClient.id)
        await db.execute(delete(OAuthClient).where(OAuthClient.created_at < today - timedelta(days=60), unused))


app = create_app()
