"""Tells every open screen that something changed for a user.

announce() runs Postgres NOTIFY inside the transaction that makes the change, so the message goes out when the change
is committed and never when it is rolled back. It carries only the user's id. Whoever listens reads the new state from
the database, so a lost or repeated message does no harm.
"""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import asyncpg
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

CHANNEL = "twiggy_changes"
log = logging.getLogger(__name__)


async def announce(db: AsyncSession, user_id: UUID) -> None:
    await db.execute(select(func.pg_notify(CHANNEL, str(user_id))))


class Changes:
    """One database connection listens for everyone and wakes the screens of the user it is about."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._watching: defaultdict[str, set[asyncio.Event]] = defaultdict(set)

    @contextmanager
    def watch(self, user_id: UUID) -> Iterator[asyncio.Event]:
        """The event is set after every change for this user. Clear it first, then read the state."""
        event, key = asyncio.Event(), str(user_id)
        self._watching[key].add(event)
        try:
            yield event
        finally:
            self._watching[key].discard(event)
            if not self._watching[key]:
                del self._watching[key]

    def screens(self, user_id: UUID) -> int:
        return len(self._watching.get(str(user_id), ()))

    async def listen(self) -> None:
        """Runs for as long as the server does, and connects again if the database goes away."""
        while True:
            try:
                await self._listen_until_lost()
            except (OSError, SQLAlchemyError, asyncpg.PostgresError) as error:
                log.warning("live updates are down, trying again: %s", type(error).__name__)
            await asyncio.sleep(1)

    async def _listen_until_lost(self) -> None:
        async with self._engine.connect() as connection:
            driver = (await connection.get_raw_connection()).driver_connection
            assert isinstance(driver, asyncpg.Connection)
            lost = asyncio.Event()
            driver.add_termination_listener(lambda _: lost.set())
            await driver.add_listener(CHANNEL, self._heard)
            self._wake(*self._watching)  # something may have changed while nobody was listening
            await lost.wait()

    def _heard(self, _connection: object, _pid: int, _channel: str, user_id: object) -> None:
        self._wake(str(user_id))

    def _wake(self, *user_ids: str) -> None:
        for user_id in user_ids:
            for event in self._watching.get(user_id, ()):
                event.set()
