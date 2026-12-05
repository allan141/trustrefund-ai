"""Fail-closed production configuration checks for identity and PostgreSQL TLS."""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import UUID


def production_environment() -> bool:
    return os.getenv("TRUSTREFUND_ENVIRONMENT", "development").strip().lower() not in {"development", "test"}


def validate_runtime_configuration() -> None:
    environment = os.getenv("TRUSTREFUND_ENVIRONMENT", "development").strip().lower()
    auth_mode = os.getenv("TRUSTREFUND_AUTH_MODE", "local").strip().lower()
    if auth_mode not in {"local", "entra"}:
        raise RuntimeError("TRUSTREFUND_AUTH_MODE must be local or entra.")
    if environment not in {"development", "test"} and auth_mode != "entra":
        raise RuntimeError("Local credential authentication is restricted to development and test.")
    if auth_mode == "entra":
        audience = os.getenv("TRUSTREFUND_ENTRA_AUDIENCE", "").strip()
        client_id = os.getenv("TRUSTREFUND_ENTRA_CLIENT_ID", "").strip()
        tenants = [item.strip().lower() for item in os.getenv("TRUSTREFUND_ENTRA_ALLOWED_TENANTS", "").split(",")
                   if item.strip()]
        if not audience or not client_id or not tenants:
            raise RuntimeError("Entra audience, SPA client ID and allowed tenant IDs are required.")
        try:
            for item in (*tenants, client_id):
                UUID(item)
        except ValueError as error:
            raise RuntimeError("Entra client and tenant IDs must be UUIDs.") from error
    from app.database import configured_database_url

    if configured_database_url():
        from app.secrets import configured_secret

        context_secret = configured_secret("TRUSTREFUND_RLS_CONTEXT_SECRET")
        if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", context_secret):
            raise RuntimeError("A URL-safe PostgreSQL tenant context key of at least 43 characters is required.")
    if environment in {"production", "prod", "staging"}:
        url = os.getenv("TRUSTREFUND_DATABASE_URL", "").strip()
        if not url and os.getenv("TRUSTREFUND_SECRET_PROVIDER", "").strip().lower() == "azure-key-vault":
            from app.secrets import configured_secret

            url = configured_secret("TRUSTREFUND_DATABASE_URL")
        parsed = urlsplit(url.replace("postgresql+psycopg://", "postgresql://", 1))
        query = parse_qs(parsed.query)
        if parsed.scheme != "postgresql" or query.get("sslmode", [""])[0] != "verify-full":
            raise RuntimeError("Production PostgreSQL requires sslmode=verify-full.")
        root_cert = query.get("sslrootcert", [""])[0]
        if not root_cert or not Path(root_cert).is_file():
            raise RuntimeError("Production PostgreSQL requires an installed SSL root certificate.")
        provider = os.getenv("TRUSTREFUND_SECRET_PROVIDER", "").strip().lower()
        if provider not in {"container-app", "azure-key-vault"}:
            raise RuntimeError("Production secrets must be supplied through Container Apps or Key Vault.")
        origins = [item.strip() for item in os.getenv("TRUSTREFUND_CORS_ORIGINS", "").split(",") if item.strip()]
        if not origins or any(
            not item.startswith("https://")
            or urlsplit(item).hostname in {"localhost", "127.0.0.1", "::1"}
            or "*" in item
            for item in origins
        ):
            raise RuntimeError("Production CORS must use explicit HTTPS origins.")
