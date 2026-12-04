"""Microsoft Entra access-token validation and server-owned identity mapping."""

from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
import jwt
from fastapi import HTTPException
from jwt import InvalidTokenError

from app.database import as_context, postgres_configured
from app.database import connect as database_connect
from app.security import ROLES, Principal

JWKS_URL = "https://login.microsoftonline.com/common/discovery/v2.0/keys"
MAX_TOKEN_LENGTH = 16_384


@dataclass
class JwksCache:
    ttl_seconds: int = 3600
    transport: httpx.AsyncBaseTransport | None = None
    _keys: dict[str, dict[str, Any]] | None = None
    _expires_at: float = 0
    _last_refresh: float = 0
    _lock: asyncio.Lock | None = None

    async def get_key(self, key_id: str) -> Any:
        if self._lock is None:
            self._lock = asyncio.Lock()
        if self._keys and self._expires_at > time.monotonic() and key_id in self._keys:
            return jwt.PyJWK.from_dict(self._keys[key_id]).key
        async with self._lock:
            now = time.monotonic()
            if self._keys and self._expires_at > now and key_id in self._keys:
                return jwt.PyJWK.from_dict(self._keys[key_id]).key
            if self._keys and self._expires_at > now and now - self._last_refresh < 30:
                raise HTTPException(401, "Valid identity token required.")
            try:
                async with httpx.AsyncClient(timeout=5, follow_redirects=False, transport=self.transport) as client:
                    response = await client.get(JWKS_URL)
                    response.raise_for_status()
                    payload = response.json()
                keys = payload.get("keys") if isinstance(payload, dict) else None
                if not isinstance(keys, list) or len(keys) > 100:
                    raise ValueError("Invalid JWKS document")
                selected = {item["kid"]: item for item in keys
                            if isinstance(item, dict) and isinstance(item.get("kid"), str)
                            and item.get("kty") == "RSA" and item.get("use", "sig") == "sig"
                            and item.get("alg", "RS256") == "RS256"}
                if not selected:
                    raise ValueError("No supported signing keys")
                self._keys = selected
                self._last_refresh = time.monotonic()
                self._expires_at = self._last_refresh + max(60, min(self.ttl_seconds, 86_400))
            except (httpx.HTTPError, ValueError, KeyError, TypeError, jwt.PyJWTError):
                if self._keys and self._expires_at > time.monotonic() and key_id in self._keys:
                    return jwt.PyJWK.from_dict(self._keys[key_id]).key
                raise HTTPException(503, "Identity provider keys are temporarily unavailable.") from None
            if key_id not in self._keys:
                raise HTTPException(401, "Valid identity token required.")
            return jwt.PyJWK.from_dict(self._keys[key_id]).key


_jwks = JwksCache()


def _configuration() -> tuple[str, frozenset[str], str]:
    audience = os.getenv("TRUSTREFUND_ENTRA_AUDIENCE", "").strip()
    allowed = frozenset(value.strip().lower() for value in
                        os.getenv("TRUSTREFUND_ENTRA_ALLOWED_TENANTS", "").split(",") if value.strip())
    scope = os.getenv("TRUSTREFUND_ENTRA_REQUIRED_SCOPE", "access_as_user").strip()
    if not audience or not allowed or not scope:
        raise HTTPException(503, "Enterprise identity is not configured.")
    try:
        if any(str(UUID(value)) != value.lower() for value in allowed):
            raise ValueError
    except ValueError:
        raise HTTPException(503, "Enterprise identity is not configured.") from None
    return audience, allowed, scope


def _identity_mapping(tenant_id: str, object_id: str) -> Principal | None:
    if not postgres_configured() and not os.getenv("TRUSTREFUND_SECURITY_DB"):
        raise HTTPException(503, "Identity mapping storage is unavailable.")
    path = os.getenv("TRUSTREFUND_SECURITY_DB")
    try:
        with as_context(database_connect(path, external_identity=(tenant_id, object_id))) as db:
            row = db.execute(
                "SELECT tenant,subject,role,scopes,active FROM external_identities "
                "WHERE issuer_tenant_id=? AND object_id=?",
                (tenant_id, object_id),
            ).fetchone()
    except Exception:  # noqa: BLE001 - database driver errors are sanitized at the auth boundary
        raise HTTPException(503, "Identity mapping storage is unavailable.") from None
    if not row or not row["active"] or row["role"] not in ROLES:
        return None
    try:
        scopes = frozenset(json.loads(row["scopes"])) & ROLES[row["role"]]
    except (TypeError, ValueError):
        return None
    return Principal(row["tenant"], row["subject"], scopes)


async def authenticate_access_token(token: str) -> Principal | None:
    if len(token) > MAX_TOKEN_LENGTH:
        return None
    audience, allowed_tenants, required_scope = _configuration()
    client_id = os.getenv("TRUSTREFUND_ENTRA_CLIENT_ID", "").strip().lower()
    if not client_id:
        raise HTTPException(503, "Enterprise identity is not configured.")
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
            return None
        key = await _jwks.get_key(header["kid"])
        unverified = jwt.decode(token, options={"verify_signature": False})
        tenant_id = str(UUID(str(unverified.get("tid", "")))).lower()
        if tenant_id not in allowed_tenants:
            return None
        issuer = f"https://login.microsoftonline.com/{tenant_id}/v2.0"
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=audience,
            issuer=issuer,
            leeway=30,
            options={"require": ["exp", "iat", "nbf", "iss", "aud", "tid", "oid", "sub"]},
        )
        object_id = str(UUID(str(claims["oid"]))).lower()
        authorized_party = str(claims.get("azp", "")).lower()
        if claims.get("ver") != "2.0" or not claims.get("sub") or authorized_party != client_id:
            return None
        scopes = claims.get("scp", "")
        if not isinstance(scopes, str) or required_scope not in scopes.split():
            return None
    except HTTPException:
        raise
    except (InvalidTokenError, ValueError, TypeError, KeyError):
        return None
    principal = await asyncio.to_thread(_identity_mapping, tenant_id, object_id)
    return principal
