"""Apply application and LangGraph schema migrations explicitly."""

from __future__ import annotations

import asyncio
import os

from alembic import command
from alembic.config import Config

from app.checkpoints import apply_checkpoint_row_security, postgres_checkpointer
from app.database import configured_database_url


async def initialize_checkpoints() -> None:
    migration_url = os.getenv("TRUSTREFUND_MIGRATION_DATABASE_URL") or configured_database_url()
    async with postgres_checkpointer(initialize=True, database_url=migration_url):
        pass


def main() -> None:
    migration_url = os.getenv("TRUSTREFUND_MIGRATION_DATABASE_URL") or configured_database_url()
    if not migration_url:
        raise SystemExit("TRUSTREFUND_MIGRATION_DATABASE_URL is required.")
    command.upgrade(Config("alembic.ini"), "head")
    if os.name == "nt":
        selector_policy = getattr(asyncio, "WindowsSelectorEventLoopPolicy", None)
        if selector_policy is None:
            raise SystemExit("Async PostgreSQL checkpoints require a SelectorEventLoop on Windows.")
        asyncio.set_event_loop_policy(selector_policy())
    asyncio.run(initialize_checkpoints())
    apply_checkpoint_row_security(migration_url)
    print("Application and LangGraph database schemas are ready.")


if __name__ == "__main__":
    main()
