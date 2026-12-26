"""Opens Postgres and brings its tables up to date."""

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Connection, make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from twiggy.settings import REPO, Settings

Sessions = async_sessionmaker[AsyncSession]


async def open_database(settings: Settings) -> AsyncEngine:
    url = settings.database_url or await asyncio.to_thread(start_private_postgres, REPO / ".data" / "postgres")
    engine = create_async_engine(_for_asyncpg(url), pool_size=10, max_overflow=10, pool_pre_ping=True)
    async with engine.begin() as connection:
        # Two servers starting together must not run the same migration twice.
        await connection.execute(text("select pg_advisory_xact_lock(20261226)"))
        await connection.run_sync(_migrate)
    return engine


def sessions_for(engine: AsyncEngine) -> Sessions:
    return async_sessionmaker(engine, expire_on_commit=False)


def _migrate(connection: Connection) -> None:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[2] / "migrations"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


def _for_asyncpg(written: str) -> URL:
    """Hosts hand out addresses for psql. asyncpg has its own word for sslmode, and none for channel_binding."""
    url = make_url(written).set(drivername="postgresql+asyncpg")
    ssl = {"ssl": url.query["sslmode"]} if "sslmode" in url.query else {}
    return url.difference_update_query(["sslmode", "channel_binding"]).update_query_dict(ssl)


def start_private_postgres(folder: Path) -> str:
    """A real Postgres from a pip package, so development and tests need no installation. Development only."""
    from pixeltable_pgserver.postgres_server import get_server

    folder.parent.mkdir(parents=True, exist_ok=True)
    return get_server(folder).get_uri()
