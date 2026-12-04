"""Apply application and LangGraph schema migrations explicitly."""

from __future__ import annotations

import asyncio
import os

from alembic import command
from alembic.config import Config

from app.checkpoints import postgres_checkpointer
from app.database import configured_database_url


async def initialize_checkpoints() -> None:
    async with postgres_checkpointer(initialize=True):
        pass


def main() -> None:
    if not configured_database_url():
        raise SystemExit("TRUSTREFUND_DATABASE_URL is required.")
    command.upgrade(Config("alembic.ini"), "head")
    if os.name == "nt":
        selector_policy = getattr(asyncio, "WindowsSelectorEventLoopPolicy", None)
        if selector_policy is None:
            raise SystemExit("Async PostgreSQL checkpoints require a SelectorEventLoop on Windows.")
        asyncio.set_event_loop_policy(selector_policy())
    asyncio.run(initialize_checkpoints())
    print("Application and LangGraph database schemas are ready.")


if __name__ == "__main__":
    main()
