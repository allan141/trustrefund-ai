"""Opt-in integration checks for an isolated, migrated PostgreSQL test database."""

from __future__ import annotations

import asyncio
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

import pytest

if os.name == "nt":
    selector_policy = getattr(asyncio, "WindowsSelectorEventLoopPolicy", None)
    if selector_policy is not None:
        asyncio.set_event_loop_policy(selector_policy())

TEST_DATABASE_URL = os.getenv("TRUSTREFUND_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set TRUSTREFUND_TEST_DATABASE_URL to a dedicated migrated test database.",
)


def anyio_backend():
    return "asyncio"


def _remove_test_tenant(tenant: str) -> None:
    from app.database import tenant_scope
    from app.security import AccessStore

    with tenant_scope(tenant), closing(AccessStore(None).connect()) as db:
        for table in (
            "workspace_claims", "session_registry", "approvals", "counters", "audit",
            "commerce_quotes", "credentials",
        ):
            db.execute(f"DELETE FROM {table} WHERE tenant=?", (tenant,))
        db.execute("DELETE FROM tenants WHERE id=?", (tenant,))


@pytest.fixture
def postgres_test_database(monkeypatch):
    from app.database import (
        close_pools,
        current_schema_revision,
        expected_schema_revision,
    )

    monkeypatch.setenv("TRUSTREFUND_DATABASE_URL", TEST_DATABASE_URL)
    close_pools()
    if current_schema_revision() != expected_schema_revision():
        pytest.fail("The dedicated test database is not at the current Alembic revision.")
    yield
    close_pools()


def test_two_store_instances_share_session_registry_and_atomic_quotas(postgres_test_database):
    from app.database import tenant_scope
    from app.security import AccessStore, Principal

    tenant = f"pgtest-{uuid4().hex[:12]}"
    other_tenant = f"pgtest-{uuid4().hex[:12]}"
    first, second = AccessStore(None), AccessStore(None)
    try:
        with tenant_scope(tenant):
            first.issue(tenant, "operator", "operator", {"chat:run"}, 600)
            principal = Principal(tenant, "operator", frozenset({"chat:run"}))
            first.register_session(principal, "session-a", f"{tenant}:operator:session-a")
            assert second.active_sessions(tenant) == [f"{tenant}:operator:session-a"]
            second.consume(principal, "integration", 60, 20)
            assert first.consume(principal, "integration", 60, 20) is None
            with closing(first.connect()) as db:
                count = db.execute(
                    "SELECT count FROM counters WHERE tenant=? AND subject=? AND bucket=?",
                    (tenant, "operator", "integration"),
                ).fetchone()["count"]
        assert count == 2
        with tenant_scope(other_tenant):
            other_principal = Principal(other_tenant, "operator", frozenset({"chat:run"}))
            first.issue(other_tenant, "operator", "operator", {"chat:run"}, 600)
            first.register_session(other_principal, "session-b", f"{other_tenant}:operator:session-b")
            second.consume(other_principal, "integration", 60, 20)
            with closing(first.connect()) as db:
                other_count = db.execute(
                    "SELECT count FROM counters WHERE tenant=? AND subject=? AND bucket=?",
                    (other_tenant, "operator", "integration"),
                ).fetchone()["count"]
        assert other_count == 1
        with tenant_scope(tenant):
            assert second.active_sessions(tenant) == [f"{tenant}:operator:session-a"]
        with tenant_scope(other_tenant):
            assert first.active_sessions(other_tenant) == [f"{other_tenant}:operator:session-b"]
    finally:
        _remove_test_tenant(tenant)
        _remove_test_tenant(other_tenant)


def test_postgres_approval_audit_and_simulation_operations_are_scoped_and_idempotent(postgres_test_database):
    from app.audit import AuditRequest, AuditStore, verify_opening
    from app.database import tenant_scope
    from app.payments import QuoteStore
    from app.schemas import Decision
    from app.security import ROLES, AccessStore, Principal
    from app.tools.agent_trust import TrustedIdentity

    tenant = f"pgtest-{uuid4().hex[:12]}"
    other_tenant = f"pgtest-{uuid4().hex[:12]}"
    access = AccessStore(None)
    requester = Principal(tenant, "operator", ROLES["operator"])
    reviewer = Principal(tenant, "analyst", ROLES["analyst"])
    digest = "d" * 64
    try:
        with tenant_scope(tenant):
            approval_id = access.request_approval(requester, digest)
            with ThreadPoolExecutor(max_workers=2) as workers:
                outcomes = list(workers.map(
                    lambda _: _review(access, reviewer, approval_id, digest),
                    range(2),
                ))
            assert outcomes.count("approved") == 1
            assert outcomes.count("conflict") == 1

            identity = TrustedIdentity(
                1532, "3UicG1GAQtP4QVsY5ine35QtkjtUftom3JcsxoCTDB2T7kqawd",
                "https://trustrefund-identity.allancavalcante141.workers.dev/agent-card.json", "a" * 64,
            )
            audit = AuditStore(None, tenant)
            request = AuditRequest(operation_id=uuid4(), decision=Decision.APROVADO, evidence_refs=["ART-43"])
            record = audit.create(request, identity, "integration-v1")
            verify_opening(record)
            assert audit.create(request, identity, "integration-v1").commitment == record.commitment
            with tenant_scope(other_tenant):
                assert AuditStore(None, other_tenant).summaries() == []

            quotes = QuoteStore(None)
            quote_principal = Principal(tenant, "consumer", ROLES["consumer"])
            approver = Principal(tenant, "commerce-reviewer", ROLES["commerce_approver"])
            quote = quotes.quote(quote_principal, uuid4(), "complete")
            quotes.approve(approver, quote["id"])
            assert quotes.settle(quote["id"], other_tenant) == "expired"
            assert quotes.settle(quote["id"], tenant) == "settled"
            assert quotes.settle(quote["id"], tenant) == "settled"
    finally:
        _remove_test_tenant(tenant)
        _remove_test_tenant(other_tenant)


def _review(access, reviewer, approval_id, digest):
    from fastapi import HTTPException

    from app.database import tenant_scope

    try:
        with tenant_scope(reviewer.tenant):
            access.approve(reviewer, approval_id, digest)
        return "approved"
    except HTTPException:
        return "conflict"


@pytest.mark.anyio
async def test_async_postgres_checkpointer_recovers_checkpoint(postgres_test_database):
    import json

    from langgraph.graph import END, START, StateGraph
    from typing_extensions import TypedDict

    from app.checkpoints import tenant_postgres_checkpointer

    class State(TypedDict):
        count: int

    async def increment(state: State) -> State:
        return {"count": state["count"] + 1}

    builder = StateGraph(State)
    builder.add_node("increment", increment)
    builder.add_edge(START, "increment")
    builder.add_edge("increment", END)
    tenant = f"pgtest-{uuid4().hex[:12]}"
    thread_id = json.dumps([tenant, "integration", str(uuid4())], separators=(",", ":"))
    config = {"configurable": {"thread_id": thread_id}}
    async with tenant_postgres_checkpointer(tenant) as saver:
        graph = builder.compile(checkpointer=saver)
        await graph.ainvoke({"count": 1}, config)
        snapshot = await graph.aget_state(config)
        assert snapshot.values["count"] == 2
        await saver.adelete_thread(thread_id)


def test_synthetic_sqlite_import_preserves_source_and_tenant_scopes(
    postgres_test_database, monkeypatch, tmp_path,
):
    from app.database import tenant_scope
    from app.security import AccessStore
    from app.tools.migrate_sqlite import apply_records, collect_sources

    tenant = f"pgtest-{uuid4().hex[:12]}"
    source = tmp_path / "synthetic-access.sqlite3"
    monkeypatch.delenv("TRUSTREFUND_DATABASE_URL", raising=False)
    legacy = AccessStore(source)
    _, token = legacy.issue(tenant, "synthetic-operator", "operator", {"chat:run"}, 600)
    original_digest = hashlib.sha256(source.read_bytes()).hexdigest()

    monkeypatch.setenv("TRUSTREFUND_DATABASE_URL", TEST_DATABASE_URL)
    snapshots, records = collect_sources(SimpleNamespace(
        security_db=str(source), payments_db=None, audit_directory=None,
    ))
    assert snapshots
    assert records["credentials"]
    apply_records(records)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == original_digest

    try:
        with tenant_scope(tenant):
            imported = AccessStore(None).authenticate(token)
        assert imported is not None
        assert imported.tenant == tenant
        assert imported.subject == "synthetic-operator"
    finally:
        _remove_test_tenant(tenant)
