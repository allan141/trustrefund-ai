"""Apply application and LangGraph schema migrations explicitly."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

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
    project_root = Path(__file__).resolve().parents[2]
    config_path = project_root / "alembic.ini"
    if not config_path.is_file():
        raise SystemExit("Alembic configuration file is missing from the application image.")
    alembic_config = Config(str(config_path))
    alembic_config.set_main_option("script_location", str(project_root / "migrations"))
    command.upgrade(alembic_config, "head")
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
