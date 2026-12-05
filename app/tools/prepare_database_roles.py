"""Provision separated runtime and migration roles without changing database contents."""

from __future__ import annotations

import os
import re

import psycopg
from psycopg import sql

ROLE_NAMES = {"trustrefund_app", "trustrefund_migrator"}
PASSWORD_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,128}\Z")


def main() -> None:
    admin_url = os.getenv("TRUSTREFUND_ADMIN_DATABASE_URL", "").strip()
    app_password = os.getenv("TRUSTREFUND_APP_PASSWORD", "")
    migrator_password = os.getenv("TRUSTREFUND_MIGRATOR_PASSWORD", "")
    if not admin_url or not PASSWORD_PATTERN.fullmatch(app_password) or not PASSWORD_PATTERN.fullmatch(migrator_password):
        raise SystemExit("Database administrator URL and two 32-128 character URL-safe passwords are required.")

    with psycopg.connect(admin_url, autocommit=True) as connection:
        database = connection.execute("SELECT current_database()").fetchone()[0]
        connection.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
        roles = (
            ("trustrefund_app", app_password, "NOBYPASSRLS NOINHERIT"),
            ("trustrefund_migrator", migrator_password, "BYPASSRLS NOINHERIT"),
        )
        for name, password, rls in roles:
            if name not in ROLE_NAMES:
                raise RuntimeError("Unexpected database role name.")
            exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (name,)).fetchone()
            if not exists:
                connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                                           "NOCREATEROLE NOREPLICATION {}")
                                    .format(sql.Identifier(name), sql.Literal(password), sql.SQL(rls)))
            else:
                connection.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                                           "NOCREATEROLE NOREPLICATION {}")
                                    .format(sql.Identifier(name), sql.Literal(password), sql.SQL(rls)))
            memberships = connection.execute(
                "SELECT 1 FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member WHERE r.rolname=%s LIMIT 1",
                (name,),
            ).fetchone()
            if memberships:
                raise RuntimeError("A managed application or migration role has unexpected role memberships.")
            connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}")
                                .format(sql.Identifier(database), sql.Identifier(name)))

        connection.execute("GRANT USAGE, CREATE ON SCHEMA public TO trustrefund_migrator")
        connection.execute("ALTER SCHEMA public OWNER TO trustrefund_migrator")
        existing_tables = connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='public'"
        ).fetchall()
        for (table,) in existing_tables:
            connection.execute(sql.SQL("ALTER TABLE public.{} OWNER TO trustrefund_migrator")
                                .format(sql.Identifier(table)))
        existing_sequences = connection.execute(
            "SELECT sequencename FROM pg_sequences WHERE schemaname='public'"
        ).fetchall()
        for (sequence,) in existing_sequences:
            connection.execute(sql.SQL("ALTER SEQUENCE public.{} OWNER TO trustrefund_migrator")
                                .format(sql.Identifier(sequence)))
    print("Database roles are prepared; database contents were not modified.")


if __name__ == "__main__":
    main()
