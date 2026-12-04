"""Lifecycle management for the shared LangGraph PostgreSQL checkpointer."""

from __future__ import annotations

from contextlib import asynccontextmanager
from os import environ

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from app.database import configured_database_url


def _psycopg_url(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


@asynccontextmanager
async def postgres_checkpointer(*, initialize: bool = False):
    url = configured_database_url()
    if not url:
        yield None
        return

    environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    manager = AsyncPostgresSaver.from_conn_string(
        _psycopg_url(url),
        serde=JsonPlusSerializer(pickle_fallback=False),
    )
    saver = await manager.__aenter__()
    try:
        if initialize:
            await saver.setup()
        yield saver
    finally:
        await manager.__aexit__(None, None, None)
