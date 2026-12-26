"""Alembic's entry point. The app passes its own connection in; see twiggy/db/engine.py.

To write a new migration:  uv run python -m twiggy.db.new_migration "what changed"
"""

from alembic import context

from twiggy.db.models import Base

connection = context.config.attributes["connection"]
context.configure(connection=connection, target_metadata=Base.metadata)
with context.begin_transaction():
    context.run_migrations()
