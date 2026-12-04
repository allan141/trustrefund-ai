"""Local environment and Azure Key Vault secret resolvers with bounded caching."""

from __future__ import annotations

import json
import os
import re
from threading import RLock
from time import monotonic
from typing import Protocol


class SecretUnavailable(RuntimeError):
    """A required secret could not be resolved from its configured source."""


class SecretResolver(Protocol):
    def get(self, name: str) -> str: ...

    def close(self) -> None: ...


class EnvironmentSecretResolver:
    def get(self, name: str) -> str:
        value = os.getenv(name, "")
        if not value:
            raise SecretUnavailable("Required secret is not configured.")
        return value

    def close(self) -> None:
        return None


class AzureKeyVaultSecretResolver:
    def __init__(self, vault_url: str, *, credential=None, client=None, cache_seconds: int = 300):
        if not vault_url.startswith("https://") or not re.fullmatch(
            r"https://[A-Za-z0-9-]+\.vault\.azure\.net/?", vault_url,
        ):
            raise ValueError("The Key Vault URL must be an HTTPS Azure vault endpoint.")
        if cache_seconds < 0 or cache_seconds > 3600:
            raise ValueError("Secret cache lifetime must be between 0 and 3600 seconds.")
        if client is None:
            from azure.identity import ManagedIdentityCredential
            from azure.keyvault.secrets import SecretClient

            client_id = os.getenv("TRUSTREFUND_AZURE_MANAGED_IDENTITY_CLIENT_ID", "").strip() or None
            credential = credential or ManagedIdentityCredential(client_id=client_id)
            client = SecretClient(vault_url=vault_url.rstrip("/"), credential=credential)
        self._client = client
        self._credential = credential
        self._cache_seconds = cache_seconds
        self._cache: dict[str, tuple[str, float]] = {}
        self._lock = RLock()

    def get(self, name: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,127}", name):
            raise ValueError("Invalid Key Vault secret name.")
        now = monotonic()
        with self._lock:
            cached = self._cache.get(name)
            if cached and cached[1] > now:
                return cached[0]
            try:
                secret = self._client.get_secret(name)
                value = secret.value
                if not isinstance(value, str) or not value:
                    raise ValueError
            except Exception:  # noqa: BLE001 - SDK and network failures are normalized here
                raise SecretUnavailable("Required secret source is unavailable.") from None
            if self._cache_seconds:
                self._cache[name] = (value, now + self._cache_seconds)
            return value

    def close(self) -> None:
        with self._lock:
            self._cache.clear()
            for resource in (self._client, self._credential):
                close = getattr(resource, "close", None)
                if callable(close):
                    close()


def create_secret_resolver() -> SecretResolver:
    provider = os.getenv("TRUSTREFUND_SECRET_PROVIDER", "environment").strip().lower()
    if provider in {"environment", "container-app"}:
        return EnvironmentSecretResolver()
    if provider == "azure-key-vault":
        url = os.getenv("TRUSTREFUND_AZURE_KEY_VAULT_URL", "").strip()
        if not url:
            raise SecretUnavailable("Key Vault is enabled but its URL is missing.")
        return AzureKeyVaultSecretResolver(
            url,
            cache_seconds=int(os.getenv("TRUSTREFUND_SECRET_CACHE_SECONDS", "300")),
        )
    raise SecretUnavailable("Unknown secret provider.")


_resolver: SecretResolver | None = None
_resolver_lock = RLock()


def configured_secret(environment_name: str) -> str:
    """Resolve from local/runtime env or a Key Vault mapping without fallback on cloud errors."""
    provider = os.getenv("TRUSTREFUND_SECRET_PROVIDER", "environment").strip().lower()
    if provider in {"environment", "container-app"}:
        value = os.getenv(environment_name, "").strip()
        if not value:
            raise SecretUnavailable("Required secret is not configured.")
        return value
    global _resolver
    with _resolver_lock:
        if _resolver is None:
            _resolver = create_secret_resolver()
        try:
            mappings = json.loads(os.getenv("TRUSTREFUND_KEY_VAULT_SECRET_MAPPINGS", "{}"))
            name = mappings.get(environment_name) or environment_name.lower().replace("_", "-")
            return _resolver.get(name)
        except (ValueError, TypeError, AttributeError):
            raise SecretUnavailable("Key Vault secret mapping is invalid.") from None


def close_secret_resolver() -> None:
    global _resolver
    with _resolver_lock:
        if _resolver is not None:
            _resolver.close()
            _resolver = None
