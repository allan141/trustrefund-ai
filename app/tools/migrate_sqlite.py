"""Copy legacy SQLite state to migrated PostgreSQL without writing to sources."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from contextlib import ExitStack, closing
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from app.database import configured_database_url, expected_schema_revision

TENANT_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
TABLE_COLUMNS = {
    "tenants": ("id", "created_at"),
    "credentials": ("id", "digest", "tenant", "subject", "role", "scopes", "expires", "revoked"),
    "counters": ("tenant", "subject", "window_start", "bucket", "count"),
    "approvals": ("id", "tenant", "requester", "payload_digest", "expires", "state"),
    "workspace_claims": ("tenant", "subject", "session", "updated_at", "snapshot"),
    "session_registry": ("tenant", "subject", "session_id", "thread_id", "updated_at"),
    "audit": ("id", "tenant", "operation", "fingerprint", "event", "opening", "commitment", "state",
              "transaction_hash", "created_at"),
    "commerce_quotes": ("id", "tenant", "subject", "request_id", "fixture", "expires", "state"),
}
KEY_COLUMNS = {
    "tenants": ("id",),
    "credentials": ("id",),
    "counters": ("tenant", "subject", "window_start", "bucket"),
    "approvals": ("id",),
    "workspace_claims": ("tenant", "subject", "session"),
    "session_registry": ("tenant", "subject", "session_id"),
    "audit": ("id",),
    "commerce_quotes": ("id",),
}
TABLE_SELECTS = {
    "tenants": 'SELECT * FROM "tenants"',
    "credentials": 'SELECT * FROM "credentials"',
    "counters": 'SELECT * FROM "counters"',
    "approvals": 'SELECT * FROM "approvals"',
    "workspace_claims": 'SELECT * FROM "workspace_claims"',
    "session_registry": 'SELECT * FROM "session_registry"',
    "audit": 'SELECT * FROM "audit"',
    "commerce_quotes": 'SELECT * FROM "commerce_quotes"',
}


class MigrationError(RuntimeError):
    pass


def _digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


class ReadOnlySnapshot:
    def __init__(self, source: Path, directory: Path):
        self.source = source.resolve(strict=True)
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.before = self.source_hashes()
        self.snapshot = directory / self.source.name
        for suffix in ("", "-wal", "-shm"):
            origin = Path(f"{self.source}{suffix}")
            if origin.exists():
                shutil.copy2(origin, Path(f"{self.snapshot}{suffix}"))

    def source_hashes(self) -> dict[str, str]:
        paths = [Path(f"{self.source}{suffix}") for suffix in ("", "-wal", "-shm")]
        return {str(path): _digest(path) for path in paths if path.is_file()}

    def connect(self):
        uri = f"file:{self.snapshot.as_posix()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=5)
        connection.row_factory = sqlite3.Row
        result = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            connection.close()
            raise MigrationError("A SQLite snapshot failed its integrity check.")
        return connection

    def assert_unchanged(self) -> None:
        if self.source_hashes() != self.before:
            raise MigrationError("A SQLite source changed during migration. Stop writers and retry from a new snapshot.")


def _table_exists(db: sqlite3.Connection, name: str) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _rows(db: sqlite3.Connection, table: str) -> list[dict[str, Any]]:
    if table not in TABLE_SELECTS or not _table_exists(db, table):
        return []
    return [dict(row) for row in db.execute(TABLE_SELECTS[table]).fetchall()]


def collect_sources(args) -> tuple[list[ReadOnlySnapshot], dict[str, list[dict[str, Any]]]]:
    paths: list[tuple[Path, str | None]] = []
    if args.security_db and Path(args.security_db).is_file():
        paths.append((Path(args.security_db), None))
    if args.payments_db and Path(args.payments_db).is_file():
        paths.append((Path(args.payments_db), None))
    if args.audit_directory and Path(args.audit_directory).is_dir():
        paths.extend((path, path.stem) for path in sorted(Path(args.audit_directory).glob("*.sqlite3")))
    if not paths:
        raise MigrationError("No SQLite source files were found at the explicitly supplied paths.")

    records = {table: [] for table in TABLE_COLUMNS}
    snapshots: list[ReadOnlySnapshot] = []
    with tempfile.TemporaryDirectory(prefix="trustrefund-migration-") as temporary:
        snapshot_root = Path(temporary)
        with ExitStack() as stack:
            for index, (path, audit_tenant) in enumerate(paths):
                snapshot = ReadOnlySnapshot(path, snapshot_root / str(index))
                snapshot.directory.mkdir(parents=True, exist_ok=True)
                snapshots.append(snapshot)
                db = stack.enter_context(closing(snapshot.connect()))
                if audit_tenant is not None:
                    if not TENANT_PATTERN.fullmatch(audit_tenant):
                        raise MigrationError("An audit database filename does not contain a valid tenant identifier.")
                    for row in _rows(db, "audit"):
                        existing_tenant = row.get("tenant")
                        if existing_tenant not in (None, audit_tenant, "local"):
                            raise MigrationError("An audit row tenant does not match its isolated source file.")
                        try:
                            event = json.loads(row["event"])
                            created_at = event["timestamp"]
                        except (KeyError, TypeError, json.JSONDecodeError) as error:
                            raise MigrationError("An audit event is missing its timestamp.") from error
                        records["audit"].append({
                            **row,
                            "tenant": audit_tenant,
                            "created_at": created_at,
                        })
                    records["tenants"].append({"id": audit_tenant})
                    continue

                for table in ("credentials", "counters", "approvals", "workspace_claims", "session_registry"):
                    if table == "workspace_claims" and not _table_exists(db, table):
                        continue
                    for row in _rows(db, table):
                        if table == "counters":
                            row["window_start"] = row.pop("window")
                        records[table].append(row)
                        tenant = row.get("tenant")
                        if tenant:
                            records["tenants"].append({"id": tenant})
                for row in _rows(db, "commerce_quotes"):
                    records["commerce_quotes"].append(row)
                    records["tenants"].append({"id": row["tenant"]})
            for snapshot in snapshots:
                snapshot.assert_unchanged()
    records["tenants"] = list({row["id"]: row for row in records["tenants"]}.values())
    return snapshots, records


def _insert_idempotently(db, table: str, row: dict[str, Any]) -> None:
    columns = tuple(column for column in TABLE_COLUMNS[table] if column in row)
    values = [row[column] for column in columns]
    primary_key = KEY_COLUMNS[table]
    where = sql.SQL(" AND ").join(sql.SQL("{} = %s").format(sql.Identifier(column)) for column in primary_key)
    selected = db.execute(
        sql.SQL("SELECT {} FROM {} WHERE ").format(
            sql.SQL(",").join(map(sql.Identifier, columns)), sql.Identifier(table),
        ) + where,
        [row[column] for column in primary_key],
    ).fetchone()
    if selected:
        if any(selected[column] != row[column] for column in columns):
            raise MigrationError(f"A PostgreSQL {table} record conflicts with the SQLite source.")
        return

    statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(",").join(map(sql.Identifier, columns)),
        sql.SQL(",").join(sql.Placeholder() for _ in columns),
    )
    db.execute(statement, values)


def apply_records(records: dict[str, list[dict[str, Any]]]) -> None:
    url = os.getenv("TRUSTREFUND_MIGRATION_DATABASE_URL", "").strip() or configured_database_url()
    if not url:
        raise MigrationError("TRUSTREFUND_MIGRATION_DATABASE_URL is required when --apply is specified.")
    url = url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(url, row_factory=dict_row) as db:
        revision = db.execute("SELECT version_num FROM alembic_version").fetchone()
        if not revision or revision["version_num"] != expected_schema_revision():
            raise MigrationError("Apply the current Alembic schema before importing SQLite records.")
        with db.transaction():
            for table in TABLE_COLUMNS:
                for row in records[table]:
                    _insert_idempotently(db, table, row)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--security-db", default=os.getenv("TRUSTREFUND_SECURITY_DB"))
    parser.add_argument("--payments-db", default=os.getenv("TRUSTREFUND_PAYMENTS_DB"))
    parser.add_argument("--audit-directory", default=os.getenv("TRUSTREFUND_AUDIT_DIRECTORY"))
    parser.add_argument("--apply", action="store_true", help="Import snapshots into the configured PostgreSQL database.")
    parser.add_argument("--confirm-writers-stopped", action="store_true",
                        help="Confirm the application has stopped writing to all source databases.")
    args = parser.parse_args()
    try:
        if not args.confirm_writers_stopped:
            raise MigrationError("Stop all SQLite writers and pass --confirm-writers-stopped before snapshotting.")
        _, records = collect_sources(args)
        if args.apply:
            apply_records(records)
        for table, rows in records.items():
            if rows:
                print(f"{table}: {len(rows)} {'imported' if args.apply else 'ready'}")
        if not args.apply:
            print("Dry run only. PostgreSQL was not changed; pass --apply after reviewing this summary.")
    except (MigrationError, OSError, sqlite3.Error, psycopg.Error) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
