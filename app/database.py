"""Shared database connections for local SQLite and distributed PostgreSQL."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Any

from psycopg import Connection
from psycopg import Error as PsycopgError
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_pools: dict[str, ConnectionPool] = {}
_pool_lock = Lock()


def configured_database_url() -> str | None:
    value = os.getenv("TRUSTREFUND_DATABASE_URL", "").strip()
    return value or None


def postgres_configured() -> bool:
    return configured_database_url() is not None


def _driver_url(value: str) -> str:
    return value.replace("postgresql+psycopg://", "postgresql://", 1)


def _pool(url: str) -> ConnectionPool:
    with _pool_lock:
        pool = _pools.get(url)
        if pool is None:
            try:
                maximum = int(os.getenv("TRUSTREFUND_DATABASE_POOL_SIZE", "4"))
            except ValueError as error:
                raise ValueError("TRUSTREFUND_DATABASE_POOL_SIZE must be an integer.") from error
            if not 1 <= maximum <= 20:
                raise ValueError("TRUSTREFUND_DATABASE_POOL_SIZE must be between 1 and 20.")
            pool = ConnectionPool(
                conninfo=_driver_url(url),
                min_size=1,
                max_size=maximum,
                timeout=5,
                kwargs={"autocommit": True, "row_factory": dict_row},
                open=True,
            )
            _pools[url] = pool
        return pool


def _postgres_placeholders(query: str) -> str:
    """Translate the existing DB-API qmark statements without touching quoted text."""
    result: list[str] = []
    quote: str | None = None
    index = 0
    while index < len(query):
        char = query[index]
        if quote:
            result.append(char)
            if char == quote:
                if index + 1 < len(query) and query[index + 1] == quote:
                    result.append(query[index + 1])
                    index += 1
                else:
                    quote = None
        elif char in {"'", '"'}:
            quote = char
            result.append(char)
        elif char == "?":
            result.append("%s")
        else:
            result.append(char)
        index += 1
    return "".join(result)


class PooledConnection:
    """Small DB-API adapter preserving existing store APIs over psycopg 3."""

    def __init__(self, pool: ConnectionPool, connection: Connection[Any]):
        self._pool = pool
        self._connection = connection
        self._closed = False

    def execute(self, query: str, parameters: Any = ()):
        statement = query.strip()
        if statement.upper() == "PRAGMA JOURNAL_MODE=WAL" or statement.upper() == "PRAGMA FOREIGN_KEYS=ON":
            return _EmptyResult()
        if statement.upper() == "BEGIN IMMEDIATE":
            statement = "BEGIN"
        return self._connection.execute(_postgres_placeholders(statement), parameters)

    def executescript(self, script: str) -> None:
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._pool.putconn(self._connection)


class _EmptyResult:
    rowcount = 0

    @staticmethod
    def fetchone():
        return None

    @staticmethod
    def fetchall():
        return []


def connect(path: Path | str | None, *, timeout: float = 5):
    url = configured_database_url()
    if url:
        pool = _pool(url)
        return PooledConnection(pool, pool.getconn(timeout=timeout))
    if path is None:
        raise RuntimeError("Configure TRUSTREFUND_DATABASE_URL or a local SQLite path.")
    local_path = Path(path)
    local_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(local_path, timeout=timeout, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def ensure_tenant(db, tenant: str) -> None:
    db.execute("INSERT INTO tenants (id) VALUES (?) ON CONFLICT(id) DO NOTHING", (tenant,))


def check_database() -> bool:
    try:
        with as_context(connect(None, timeout=2)) as db:
            db.execute("SELECT 1").fetchone()
        return True
    except (OSError, RuntimeError, PsycopgError, sqlite3.Error, ValueError):
        return False


@contextmanager
def as_context(connection):
    try:
        yield connection
    finally:
        connection.close()


def close_pools() -> None:
    with _pool_lock:
        pools = list(_pools.values())
        _pools.clear()
    for pool in pools:
        pool.close(timeout=2)


def integrity_error(error: BaseException) -> bool:
    if isinstance(error, sqlite3.IntegrityError):
        return True
    return isinstance(error, PsycopgError) and getattr(error, "sqlstate", None) == "23505"


def current_schema_revision() -> str | None:
    if not postgres_configured():
        return None
    try:
        with as_context(connect(None)) as db:
            row = db.execute("SELECT version_num FROM alembic_version").fetchone()
            return row["version_num"] if row else None
    except (OSError, RuntimeError, PsycopgError, sqlite3.Error, ValueError):
        return None


def expected_schema_revision() -> str:
    return os.getenv("TRUSTREFUND_SCHEMA_REVISION", "20261203_0001")
