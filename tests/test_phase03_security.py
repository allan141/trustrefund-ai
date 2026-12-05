"""Synthetic authentication, secret-resolution, telemetry and security regressions."""

from __future__ import annotations

import asyncio
import base64
import json
import time
from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException


def _encoded_integer(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _entra_setup(monkeypatch, tmp_path):
    from app.entra import JWKS_URL, JwksCache

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private.public_key().public_numbers()
    key = {"kty": "RSA", "use": "sig", "alg": "RS256", "kid": "synthetic-key",
           "n": _encoded_integer(public.n), "e": _encoded_integer(public.e)}
    transport = httpx.MockTransport(lambda request: httpx.Response(
        200, json={"keys": [key]}, request=request,
    ) if str(request.url) == JWKS_URL else httpx.Response(404, request=request))
    monkeypatch.setattr("app.entra._jwks", JwksCache(transport=transport))
    issuer_tenant = str(uuid4())
    object_id = str(uuid4())
    api_id = str(uuid4())
    client_id = str(uuid4())
    monkeypatch.setenv("TRUSTREFUND_ENTRA_AUDIENCE", f"api://{api_id}")
    monkeypatch.setenv("TRUSTREFUND_ENTRA_CLIENT_ID", client_id)
    monkeypatch.setenv("TRUSTREFUND_ENTRA_ALLOWED_TENANTS", issuer_tenant)
    monkeypatch.setenv("TRUSTREFUND_ENTRA_REQUIRED_SCOPE", "access_as_user")
    monkeypatch.setenv("TRUSTREFUND_SECURITY_DB", str(tmp_path / "identities.sqlite3"))
    monkeypatch.delenv("TRUSTREFUND_DATABASE_URL", raising=False)
    from app.security import AccessStore

    store = AccessStore(tmp_path / "identities.sqlite3")
    with closing(store.connect(tenant="demo")) as db:
        db.execute("INSERT INTO tenants(id) VALUES (?) ON CONFLICT(id) DO NOTHING", ("demo",))
        db.execute(
            "INSERT INTO external_identities VALUES (?,?,?,?,?,?,1)",
            (issuer_tenant, object_id, "demo", "analyst", "analyst", json.dumps(["chat:run", "sessions:reset"])),
        )

    def issue(*, audience=None, expires=None, signing_key=None, tid=None, oid=None, client=None):
        now = int(time.time())
        payload = {
            "iss": f"https://login.microsoftonline.com/{tid or issuer_tenant}/v2.0",
            "aud": audience or f"api://{api_id}", "exp": expires if expires is not None else now + 300,
            "nbf": now - 2, "iat": now - 2, "tid": tid or issuer_tenant,
            "oid": oid or object_id, "sub": "synthetic-subject", "scp": "access_as_user profile",
            "ver": "2.0", "azp": client or client_id,
        }
        return jwt.encode(payload, signing_key or private, algorithm="RS256", headers={"kid": "synthetic-key"})

    return issue, issuer_tenant, object_id


def test_entra_valid_token_maps_to_server_owned_role_and_scopes(monkeypatch, tmp_path):
    from app.entra import authenticate_access_token

    issue, _, _ = _entra_setup(monkeypatch, tmp_path)
    principal = asyncio.run(authenticate_access_token(issue()))
    assert principal is not None
    assert (principal.tenant, principal.subject) == ("demo", "analyst")
    assert principal.scopes == frozenset({"chat:run"})


@pytest.mark.parametrize("case", ["expired", "wrong_audience", "wrong_tenant", "wrong_client", "bad_signature"])
def test_entra_rejects_invalid_or_unmapped_tokens(monkeypatch, tmp_path, case):
    from app.entra import authenticate_access_token

    issue, _, _ = _entra_setup(monkeypatch, tmp_path)
    options = {
        "expired": {"expires": int(time.time()) - 60},
        "wrong_audience": {"audience": "api://other"},
        "wrong_tenant": {"tid": str(uuid4())},
        "wrong_client": {"client": str(uuid4())},
        "bad_signature": {"signing_key": rsa.generate_private_key(public_exponent=65537, key_size=2048)},
    }
    assert asyncio.run(authenticate_access_token(issue(**options[case]))) is None


def test_entra_jwks_outage_is_distinct_from_invalid_credentials(monkeypatch):
    from app.entra import JwksCache

    transport = httpx.MockTransport(lambda request: httpx.Response(503, request=request))
    cache = JwksCache(transport=transport)

    with pytest.raises(HTTPException) as error:
        asyncio.run(cache.get_key("synthetic-key"))
    assert error.value.status_code == 503


def test_unknown_jwks_key_refresh_is_rate_limited():
    from app.entra import JwksCache

    calls = 0

    def respond(request):
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"keys": [{
            "kty": "RSA", "use": "sig", "alg": "RS256", "kid": "known",
            "n": "AQAB", "e": "AQAB",
        }]}, request=request)

    cache = JwksCache(transport=httpx.MockTransport(respond))
    for _ in range(2):
        with pytest.raises(HTTPException) as error:
            asyncio.run(cache.get_key("unknown"))
        assert error.value.status_code == 401
    assert calls == 1


def test_local_authentication_fails_closed_outside_development(monkeypatch):
    from app.security import require

    monkeypatch.setenv("TRUSTREFUND_ENVIRONMENT", "production")
    monkeypatch.setenv("TRUSTREFUND_AUTH_MODE", "local")

    async def call():
        dependency = require(None)
        return await anext(dependency(credentials=None))

    with pytest.raises(HTTPException) as error:
        asyncio.run(call())
    assert error.value.status_code == 503


def test_production_configuration_requires_entra_tls_and_https_origins(monkeypatch, tmp_path):
    from app.runtime_config import validate_runtime_configuration

    cert = tmp_path / "root.pem"
    cert.write_text("synthetic certificate placeholder", encoding="ascii")
    monkeypatch.setenv("TRUSTREFUND_ENVIRONMENT", "production")
    monkeypatch.setenv("TRUSTREFUND_AUTH_MODE", "entra")
    monkeypatch.setenv("TRUSTREFUND_ENTRA_AUDIENCE", "api://synthetic")
    monkeypatch.setenv("TRUSTREFUND_ENTRA_CLIENT_ID", str(uuid4()))
    monkeypatch.setenv("TRUSTREFUND_ENTRA_ALLOWED_TENANTS", str(uuid4()))
    monkeypatch.setenv("TRUSTREFUND_DATABASE_URL", f"postgresql://app@db/trustrefund?sslmode=verify-full&sslrootcert={cert}")
    monkeypatch.setenv("TRUSTREFUND_SECRET_PROVIDER", "container-app")
    monkeypatch.setenv("TRUSTREFUND_RLS_CONTEXT_SECRET", "synthetic-context-secret-" + "a" * 32)
    monkeypatch.setenv("TRUSTREFUND_CORS_ORIGINS", "https://dashboard.example.test")
    validate_runtime_configuration()
    monkeypatch.setenv("TRUSTREFUND_CORS_ORIGINS", "https://localhost")
    with pytest.raises(RuntimeError):
        validate_runtime_configuration()


def test_key_vault_secret_rotation_cache_and_failure_are_sanitized():
    from app.secrets import AzureKeyVaultSecretResolver, SecretUnavailable

    class Client:
        value = "synthetic-first"
        calls = 0

        def get_secret(self, name):
            assert name == "gemini-key"
            self.calls += 1
            return SimpleNamespace(value=self.value)

    client = Client()
    resolver = AzureKeyVaultSecretResolver("https://synthetic.vault.azure.net", client=client, cache_seconds=0)
    assert resolver.get("gemini-key") == "synthetic-first"
    client.value = "synthetic-rotated"
    assert resolver.get("gemini-key") == "synthetic-rotated"
    assert client.calls == 2

    def unavailable(_name):
        raise RuntimeError("secret-value-must-not-escape")

    client.get_secret = unavailable
    with pytest.raises(SecretUnavailable) as error:
        resolver.get("gemini-key")
    assert "secret-value-must-not-escape" not in str(error.value)


def test_rls_context_signature_is_bound_to_all_identity_fields():
    from app.database import tenant_context_signature

    secret = "synthetic-context-secret-" + "a" * 32
    signature = tenant_context_signature("org-a", "digest-a", "entra-tenant", "entra-object", secret=secret)
    assert len(signature) == 64
    assert signature != tenant_context_signature("org-b", "digest-a", "entra-tenant", "entra-object", secret=secret)
    assert signature != tenant_context_signature("org-a", "digest-a", "entra-tenant", "other-object", secret=secret)
    with pytest.raises(RuntimeError):
        tenant_context_signature("org-a", secret="short")


def test_pool_checkout_sets_and_clears_all_tenant_context_values(monkeypatch):
    from psycopg.pq import TransactionStatus

    from app.database import PooledConnection

    secret = "synthetic-context-secret-" + "a" * 32
    monkeypatch.setenv("TRUSTREFUND_RLS_CONTEXT_SECRET", secret)

    class Connection:
        autocommit = True

        def __init__(self):
            self.calls = []
            self.info = SimpleNamespace(transaction_status=TransactionStatus.IDLE)

        def execute(self, query, params=()):
            self.calls.append((query, params))
            if query == "BEGIN":
                self.info.transaction_status = TransactionStatus.INTRANS

        def rollback(self):
            self.info.transaction_status = TransactionStatus.IDLE

        def commit(self):
            self.info.transaction_status = TransactionStatus.IDLE

    class Pool:
        def __init__(self):
            self.returned = None

        def putconn(self, connection, close=False):
            self.returned = (connection, close)

    connection, pool = Connection(), Pool()
    leased = PooledConnection(pool, connection, tenant="org-a", credential_digest="digest-a",
                              external_identity=("entra-tenant", "entra-object"))
    leased.execute("SELECT 1")
    leased.commit()
    leased.execute("SELECT 2")
    leased.close()
    transaction_settings = [
        params for query, params in connection.calls
        if query == "SELECT set_config(%s, %s, true)"
    ]
    from app.database import tenant_context_signature

    assert transaction_settings == [
        ("app.tenant_id", "org-a"), ("app.credential_digest", "digest-a"),
        ("app.external_tid", "entra-tenant"), ("app.external_oid", "entra-object"),
        ("app.context_signature", tenant_context_signature(
            "org-a", "digest-a", "entra-tenant", "entra-object", secret=secret,
        )),
    ] * 2
    assert connection.info.transaction_status == TransactionStatus.IDLE
    assert pool.returned == (connection, False)


def test_model_telemetry_never_records_prompts_tokens_or_provider_errors(caplog):
    from unittest.mock import patch

    from app.telemetry import ModelTelemetry

    telemetry = ModelTelemetry()
    with patch("app.telemetry.emit") as emit:
        telemetry.on_chat_model_start({}, [[SimpleNamespace(content="synthetic private prompt")]], run_id="run")
        telemetry.on_llm_error(RuntimeError("synthetic private provider error"), run_id="run")
    rendered = json.dumps([call.args for call in emit.call_args_list])
    assert "synthetic private" not in rendered
