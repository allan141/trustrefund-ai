"""Replace the shared RLS HMAC key during a controlled maintenance window."""

from __future__ import annotations

import re

import psycopg

from app.database import configured_database_url
from app.secrets import configured_secret

KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{43,128}\Z")


def main() -> None:
    import os

    database_url = os.getenv("TRUSTREFUND_MIGRATION_DATABASE_URL", "").strip() or configured_database_url()
    key = configured_secret("TRUSTREFUND_RLS_CONTEXT_SECRET")
    if not database_url or not KEY_PATTERN.fullmatch(key):
        raise SystemExit("A migration database URL and a URL-safe RLS context key are required.")
    with psycopg.connect(database_url.replace("postgresql+psycopg://", "postgresql://", 1)) as connection:
        result = connection.execute(
            "UPDATE trustrefund_rls_context_keys SET secret=%s WHERE singleton=true",
            (key.encode("ascii"),),
        )
        if result.rowcount != 1:
            raise SystemExit("The RLS context key table is not at the expected schema revision.")
    print("RLS context key updated. Restarted application instances must use the matching secret.")


if __name__ == "__main__":
    main()
