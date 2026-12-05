"""Tenant-scoped access control and local credential state."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.database import (
    configured_database_url,
    ensure_tenant,
    postgres_configured,
    tenant_scope,
)
from app.database import connect as database_connect

ROLES = {
    "administrator": frozenset({"sessions:reset"}),
    "operator": frozenset({"chat:run", "insurer:read", "protocol:request", "audit:create", "claims:read"}),
    "analyst": frozenset({"chat:run", "insurer:read", "protocol:approve", "audit:read", "claims:read"}),
    "auditor": frozenset({"audit:read", "audit:verify"}),
    "reconciler": frozenset({"audit:pending", "audit:anchor", "audit:verify"}),
    "consumer": frozenset({"commerce:consume"}),
    "commerce_approver": frozenset({"commerce:approve"}),
}
IDENTIFIER = r"[a-z][a-z0-9_-]{0,63}"
CREDENTIAL_FORMAT = re.compile(r"[A-Za-z0-9_-]{43}")
logger = logging.getLogger("trustrefund.security")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.INFO)
logger.propagate = False


@dataclass(frozen=True)
class Principal:
    tenant: str
    subject: str
    scopes: frozenset[str]


current_principal: ContextVar[Principal | None] = ContextVar("current_principal", default=None)


def security_event(event: str, outcome: str) -> None:
    logger.info("%s", json.dumps({
        "timestamp": datetime.now(UTC).isoformat(),
        "event": event,
        "outcome": outcome,
    }, separators=(",", ":")))


class AccessStore:
    def __init__(self, path: Path | None):
        self.path = path
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            if not postgres_configured():
                db.executescript(
                    """CREATE TABLE IF NOT EXISTS tenants (
                   id TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                   CREATE TABLE IF NOT EXISTS credentials (
                   id TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, tenant TEXT NOT NULL,
                   subject TEXT NOT NULL, role TEXT NOT NULL, scopes TEXT NOT NULL,
                   expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0,
                   FOREIGN KEY (tenant) REFERENCES tenants(id) ON DELETE RESTRICT);
                   CREATE TABLE IF NOT EXISTS counters (
                   tenant TEXT NOT NULL, subject TEXT NOT NULL, window INTEGER NOT NULL,
                   bucket TEXT NOT NULL, count INTEGER NOT NULL,
                   PRIMARY KEY(tenant,subject,window,bucket),
                   FOREIGN KEY (tenant) REFERENCES tenants(id) ON DELETE CASCADE);
                   CREATE TABLE IF NOT EXISTS approvals (
                   id TEXT PRIMARY KEY, tenant TEXT NOT NULL, requester TEXT NOT NULL,
                   payload_digest TEXT NOT NULL, expires INTEGER NOT NULL, state TEXT NOT NULL,
                   FOREIGN KEY (tenant) REFERENCES tenants(id) ON DELETE CASCADE);
                   CREATE TABLE IF NOT EXISTS workspace_claims (
                   tenant TEXT NOT NULL, subject TEXT NOT NULL, session TEXT NOT NULL,
                   updated_at TEXT NOT NULL, snapshot TEXT NOT NULL,
                   PRIMARY KEY(tenant,subject,session),
                   FOREIGN KEY (tenant) REFERENCES tenants(id) ON DELETE CASCADE);
                   CREATE TABLE IF NOT EXISTS session_registry (
                   tenant TEXT NOT NULL, subject TEXT NOT NULL, session_id TEXT NOT NULL,
                   thread_id TEXT NOT NULL UNIQUE, updated_at TEXT NOT NULL,
                   PRIMARY KEY(tenant,subject,session_id),
                   FOREIGN KEY (tenant) REFERENCES tenants(id) ON DELETE CASCADE);
                   CREATE TABLE IF NOT EXISTS external_identities (
                   issuer_tenant_id TEXT NOT NULL, object_id TEXT NOT NULL, tenant TEXT NOT NULL,
                   subject TEXT NOT NULL, role TEXT NOT NULL, scopes TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
                   PRIMARY KEY(issuer_tenant_id,object_id), FOREIGN KEY (tenant) REFERENCES tenants(id) ON DELETE CASCADE);"""
                )
                with closing(self.connect()) as db:
                    db.execute("INSERT OR IGNORE INTO tenants(id) SELECT DISTINCT tenant FROM credentials")
                    db.execute("CREATE INDEX IF NOT EXISTS ix_approvals_tenant_state_expiry ON approvals(tenant,state,expires)")
                    db.execute("CREATE INDEX IF NOT EXISTS ix_session_registry_tenant_updated ON session_registry(tenant,updated_at)")

    def connect(self, **context):
        return database_connect(self.path, timeout=5, **context)

    def issue(self, tenant: str, subject: str, role: str, scopes: set[str], ttl: int,
              replace_id: str | None = None) -> tuple[str, str]:
        if (
            not re.fullmatch(IDENTIFIER, tenant) or not re.fullmatch(IDENTIFIER, subject)
            or role not in ROLES or not scopes or not scopes <= ROLES[role] or not 1 <= ttl <= 86400
        ):
            raise ValueError("Invalid identity, role, scopes or lifetime.")
        token = secrets.token_urlsafe(32)
        credential_id = str(uuid4())
        with closing(self.connect(tenant=tenant)) as db:
            db.execute("BEGIN IMMEDIATE")
            ensure_tenant(db, tenant)
            if replace_id:
                updated = db.execute(
                    """UPDATE credentials SET revoked=1
                       WHERE id=? AND tenant=? AND subject=? AND revoked=0""",
                    (replace_id, tenant, subject),
                )
                if updated.rowcount != 1:
                    raise ValueError("Credential cannot be rotated for this identity.")
            db.execute("INSERT INTO credentials VALUES (?,?,?,?,?,?,?,0)",
                       (credential_id, hashlib.sha256(token.encode()).hexdigest(), tenant, subject,
                        role, json.dumps(sorted(scopes)), int(time.time()) + ttl))
            db.commit()
        security_event("credential_rotated" if replace_id else "credential_issued", "success")
        return credential_id, token

    def revoke(self, credential_id: str, tenant: str | None = None) -> bool:
        with closing(self.connect(tenant=tenant)) as db:
            result = db.execute("UPDATE credentials SET revoked=1 WHERE id=? AND revoked=0", (credential_id,))
            db.commit()
        security_event("credential_revoked", "success" if result.rowcount else "not_found")
        return bool(result.rowcount)

    def authenticate(self, token: str) -> Principal | None:
        if not CREDENTIAL_FORMAT.fullmatch(token):
            return None
        digest = hashlib.sha256(token.encode()).hexdigest()
        with closing(self.connect(credential_digest=digest)) as db:
            row = db.execute("SELECT * FROM credentials WHERE digest=? AND revoked=0 AND expires>?",
                             (digest, int(time.time()))).fetchone()
        if row is None or not hmac.compare_digest(row["digest"], digest):
            return None
        scopes = frozenset(json.loads(row["scopes"])) & ROLES.get(row["role"], frozenset())
        return Principal(row["tenant"], row["subject"], scopes)

    def consume(self, principal: Principal, bucket: str, seconds: int, limit: int) -> None:
        window = int(time.time()) // seconds * seconds
        with closing(self.connect(tenant=principal.tenant)) as db:
            ensure_tenant(db, principal.tenant)
            if postgres_configured():
                db.execute("DELETE FROM counters WHERE window_start<?", (window - 86400,))
                count = db.execute(
                    """INSERT INTO counters(tenant,subject,window_start,bucket,count) VALUES (?,?,?,?,1)
                       ON CONFLICT(tenant,subject,window_start,bucket) DO UPDATE SET count=counters.count+1
                       RETURNING count""", (principal.tenant, principal.subject, window, bucket),
                ).fetchone()["count"]
            else:
                db.execute("DELETE FROM counters WHERE window<?", (window - 86400,))
                count = db.execute(
                    """INSERT INTO counters VALUES (?,?,?,?,1)
                       ON CONFLICT(tenant,subject,window,bucket) DO UPDATE SET count=count+1
                       RETURNING count""", (principal.tenant, principal.subject, window, bucket),
                ).fetchone()["count"]
            db.commit()
        if count > limit:
            security_event("quota", "denied")
            raise HTTPException(429, "Request limit exceeded.", headers={"Retry-After": str(seconds)})

    def request_approval(self, principal: Principal, digest: str) -> str:
        with closing(self.connect(tenant=principal.tenant)) as db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            if postgres_configured():
                import hashlib

                lock_key = int.from_bytes(hashlib.sha256(
                    f"{principal.tenant}\0{principal.subject}\0{digest}".encode(),
                ).digest()[:8], "big", signed=True)
                db.execute("SELECT pg_advisory_xact_lock(?)", (lock_key,))
            ensure_tenant(db, principal.tenant)
            active = db.execute(
                """SELECT id,state FROM approvals WHERE tenant=? AND requester=? AND payload_digest=?
                   AND (expires>? OR state='consumed') ORDER BY expires DESC LIMIT 1""",
                (principal.tenant, principal.subject, digest, now),
            ).fetchone()
            if active:
                return active["id"]
            approval_id = str(uuid4())
            db.execute("INSERT INTO approvals VALUES (?,?,?,?,?,'pending')",
                       (approval_id, principal.tenant, principal.subject, digest, now + 900))
            db.commit()
        security_event("protocol_approval_requested", "success")
        return approval_id

    def consume_approval(self, principal: Principal, approval_id: str, digest: str) -> None:
        with closing(self.connect(tenant=principal.tenant)) as db:
            result = db.execute(
                """UPDATE approvals SET state='consumed' WHERE id=? AND tenant=? AND requester=?
                   AND payload_digest=? AND state='approved' AND expires>?""",
                (approval_id, principal.tenant, principal.subject, digest, int(time.time())),
            )
            db.commit()
        if not result.rowcount:
            security_event("protocol_execution", "denied")
            raise HTTPException(409, "Matching executable approval is unavailable.")
        security_event("protocol_approval_consumed", "success")

    def approvals(self, principal: Principal) -> list[dict]:
        with closing(self.connect(tenant=principal.tenant)) as db:
            return [dict(row) for row in db.execute(
                """SELECT id,payload_digest,expires FROM approvals WHERE tenant=? AND requester<>?
                   AND state='pending' AND expires>? ORDER BY expires LIMIT 100""",
                (principal.tenant, principal.subject, int(time.time())),
            )]

    def approve(self, principal: Principal, approval_id: str, expected_digest: str) -> None:
        self.review(principal, approval_id, expected_digest, "approved")

    def review(self, principal: Principal, approval_id: str, expected_digest: str, state: str) -> None:
        with closing(self.connect(tenant=principal.tenant)) as db:
            result = db.execute(
                """UPDATE approvals SET state=? WHERE id=? AND tenant=? AND requester<>?
                   AND payload_digest=? AND state='pending' AND expires>?""",
                (state, approval_id, principal.tenant, principal.subject, expected_digest, int(time.time())),
            )
            db.commit()
        if not result.rowcount:
            security_event("protocol_approval", "denied")
            raise HTTPException(404, "Pending approval not found.")
        security_event("protocol_approval", "success")

    def register_session(self, principal: Principal, session_id: str, thread_id: str) -> None:
        now = datetime.now(UTC).isoformat()
        with closing(self.connect(tenant=principal.tenant)) as db:
            ensure_tenant(db, principal.tenant)
            db.execute(
                """INSERT INTO session_registry VALUES (?,?,?,?,?)
                   ON CONFLICT(tenant,subject,session_id) DO UPDATE SET
                   thread_id=excluded.thread_id,updated_at=excluded.updated_at""",
                (principal.tenant, principal.subject, session_id, thread_id, now),
            )
            db.commit()

    def active_sessions(self, tenant: str) -> list[str]:
        with closing(self.connect(tenant=tenant)) as db:
            return [row["thread_id"] for row in db.execute(
                "SELECT thread_id FROM session_registry WHERE tenant=? ORDER BY updated_at",
                (tenant,),
            ).fetchall()]

    def remove_session(self, tenant: str, thread_id: str) -> None:
        with closing(self.connect(tenant=tenant)) as db:
            db.execute("DELETE FROM session_registry WHERE tenant=? AND thread_id=?", (tenant, thread_id))
            db.commit()


def access_store() -> AccessStore:
    path = os.getenv("TRUSTREFUND_SECURITY_DB")
    if not path and not configured_database_url():
        raise HTTPException(503, "Access control is unavailable.")
    try:
        return AccessStore(Path(path) if path else None)
    except (OSError, sqlite3.Error, ValueError, RuntimeError):
        raise HTTPException(503, "Access control is unavailable.") from None


def require(scope: str | None):
    async def authorize(credentials: Annotated[HTTPAuthorizationCredentials | None,
                                               Depends(HTTPBearer(auto_error=False))]):
        mode = os.getenv("TRUSTREFUND_AUTH_MODE", "local").strip().lower()
        if mode == "entra":
            from app.entra import authenticate_access_token

            principal = await authenticate_access_token(credentials.credentials) if credentials else None
            db = access_store() if principal else None
        elif mode == "local":
            if os.getenv("TRUSTREFUND_ENVIRONMENT", "development").strip().lower() not in {"development", "test"}:
                raise HTTPException(503, "Local authentication is disabled outside development and test environments.")
            db = access_store() if credentials else None
            principal = db.authenticate(credentials.credentials) if db and credentials else None
        else:
            raise HTTPException(503, "Authentication provider is not configured.")
        if principal is None:
            security_event("authentication", "denied")
            raise HTTPException(401, "Valid credentials required.", headers={"WWW-Authenticate": "Bearer"})
        if scope is not None and scope not in principal.scopes:
            security_event("authorization", "denied")
            raise HTTPException(403, "Permission denied.")
        context = tenant_scope(principal.tenant)
        context.__enter__()
        principal_context = current_principal.set(principal)
        try:
            db.consume(principal, "requests", 60, 60)
            if scope == "chat:run":
                db.consume(principal, "chat", 86400, 100)
                db.consume(Principal(principal.tenant, "", frozenset()), "organization-chat", 86400, 1000)
            security_event("authorization", "allowed")
            yield principal
        finally:
            current_principal.reset(principal_context)
            context.__exit__(None, None, None)
    return authorize


def insurer_principal(scope: str, card: str) -> Principal:
    principal = current_principal.get()
    if not principal or scope not in principal.scopes:
        security_event("insurer_tool", "denied")
        raise PermissionError("Insurer tool is not authorized.")
    try:
        assignments = json.loads(os.getenv("TRUSTREFUND_INSURER_ASSIGNMENTS", "{}"))
        allowed = assignments.get(principal.tenant, {}).get(principal.subject, [])
        elsewhere = any(
            card in cards for tenant, subjects in assignments.items() if tenant != principal.tenant
            for cards in subjects.values()
        )
        if isinstance(allowed, list) and card in allowed and not elsewhere:
            return principal
    except (TypeError, ValueError, AttributeError):
        pass
    security_event("insurer_tool", "denied")
    raise PermissionError("Insurer resource is not authorized.")
