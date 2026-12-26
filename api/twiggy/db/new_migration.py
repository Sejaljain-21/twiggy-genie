"""Compares the models with the database and writes the difference as a migration."""

import asyncio
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection

from twiggy.db.engine import open_database
from twiggy.settings import Settings


def _write(connection: Connection) -> None:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[2] / "migrations"))
    config.attributes["connection"] = connection
    command.revision(config, message=sys.argv[1], autogenerate=True)


async def main() -> None:
    engine = await open_database(Settings())
    async with engine.begin() as connection:
        await connection.run_sync(_write)
    await engine.dispose()


asyncio.run(main())
