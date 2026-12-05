"""Lifecycle management for the shared LangGraph PostgreSQL checkpointer."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from os import environ
from weakref import WeakKeyDictionary

import psycopg
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg import AsyncConnection
from psycopg.rows import dict_row

from app.database import configured_database_url, tenant_context_signature

_checkpoint_limiters: WeakKeyDictionary = WeakKeyDictionary()


def _checkpoint_limiter() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    limiter = _checkpoint_limiters.get(loop)
    if limiter is None:
        try:
            limit = int(environ.get("TRUSTREFUND_CHECKPOINT_CONNECTION_LIMIT", "2"))
        except ValueError as error:
            raise RuntimeError("TRUSTREFUND_CHECKPOINT_CONNECTION_LIMIT must be a positive integer.") from error
        if not 1 <= limit <= 20:
            raise RuntimeError("TRUSTREFUND_CHECKPOINT_CONNECTION_LIMIT must be between 1 and 20.")
        limiter = asyncio.Semaphore(limit)
        _checkpoint_limiters[loop] = limiter
    return limiter


def _psycopg_url(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


@asynccontextmanager
async def postgres_checkpointer(*, initialize: bool = False, database_url: str | None = None):
    url = database_url or configured_database_url()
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


@asynccontextmanager
async def tenant_postgres_checkpointer(tenant: str):
    """Use a request-owned connection so concurrent tenants cannot share GUC state."""
    url = configured_database_url()
    if not url:
        yield None
        return
    environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    async with _checkpoint_limiter(), await AsyncConnection.connect(
        _psycopg_url(url), autocommit=True, row_factory=dict_row,
        connect_timeout=5, application_name="trustrefund-checkpoint-request",
    ) as connection:
        await connection.execute("SELECT set_config('app.tenant_id', %s, false)", (tenant,))
        await connection.execute(
            "SELECT set_config('app.context_signature', %s, false)",
            (tenant_context_signature(tenant),),
        )
        yield AsyncPostgresSaver(
            connection,
            serde=JsonPlusSerializer(pickle_fallback=False),
        )


def apply_checkpoint_row_security(database_url: str) -> None:
    """Apply tenant RLS to LangGraph tables after the migrator creates them."""
    expression = "CASE WHEN left(thread_id, 2) = '[\"' " \
        "THEN split_part(substring(thread_id FROM 3), '\",\"', 1) ELSE NULL END"
    with psycopg.connect(_psycopg_url(database_url), autocommit=True) as connection:
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            connection.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            connection.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            connection.execute(f"DROP POLICY IF EXISTS {table}_tenant_scope ON {table}")
            connection.execute(
                f"CREATE POLICY {table}_tenant_scope ON {table} USING "
                f"(({expression}) = public.trustrefund_current_tenant()) "
                f"WITH CHECK (({expression}) = public.trustrefund_current_tenant())"
            )
            connection.execute(
                f"CREATE INDEX IF NOT EXISTS ix_{table}_app_tenant ON {table} (({expression}))"
            )
            connection.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO trustrefund_app")
        connection.execute("GRANT SELECT ON checkpoint_migrations TO trustrefund_app")
