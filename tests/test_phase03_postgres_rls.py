"""Opt-in RLS checks using a dedicated non-owner, NOBYPASSRLS database role."""

from __future__ import annotations

import json
import os
from contextlib import closing
from uuid import uuid4

import pytest
from psycopg.errors import InsufficientPrivilege

DATABASE_URL = os.getenv("TRUSTREFUND_RLS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set TRUSTREFUND_RLS_TEST_DATABASE_URL to a dedicated migrated app-role test database.",
)


@pytest.fixture
def rls_database(monkeypatch):
    from app.database import application_role_is_safe, close_pools

    monkeypatch.setenv("TRUSTREFUND_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("TRUSTREFUND_DATABASE_POOL_SIZE", "1")
    close_pools()
    assert application_role_is_safe(), "The test role must be non-owner/NOBYPASSRLS and every tenant table must force RLS."
    yield
    close_pools()


def test_rls_isolates_tenants_and_clears_reused_connection_context(rls_database):
    from app.database import connect, tenant_scope
    from app.security import AccessStore

    access = AccessStore(None)
    tenant_a, tenant_b = f"rlsa-{uuid4().hex[:12]}", f"rlsb-{uuid4().hex[:12]}"
    try:
        access.issue(tenant_a, "operator", "operator", {"chat:run"}, 600)
        access.issue(tenant_b, "operator", "operator", {"chat:run"}, 600)
        process_ids = []
        for tenant in (tenant_a, tenant_b, tenant_a):
            with tenant_scope(tenant), closing(connect(None)) as db:
                process_ids.append(db.execute("SELECT pg_backend_pid() AS id").fetchone()["id"])
                rows = db.execute("SELECT id,tenant FROM credentials").fetchall()
                assert rows and all(row["id"] and row["tenant"] == tenant for row in rows)
                assert db.execute("SELECT id FROM tenants WHERE id=?", (tenant_b if tenant != tenant_b else tenant_a,)).fetchone() is None
                other_rows = db.execute("SELECT id FROM credentials WHERE tenant=?", (tenant_b if tenant == tenant_a else tenant_a,))
                assert other_rows.fetchone() is None
                assert other_rows.rowcount == 0
                updated = db.execute("UPDATE credentials SET revoked=1 WHERE tenant=?", (tenant_b if tenant == tenant_a else tenant_a,))
                assert updated.rowcount == 0
                deleted = db.execute("DELETE FROM credentials WHERE tenant=?", (tenant_b if tenant == tenant_a else tenant_a,))
                assert deleted.rowcount == 0
        assert process_ids[0] == process_ids[1] == process_ids[2]

        with tenant_scope(tenant_a), closing(connect(None)) as db:
            db.execute("SELECT set_config('app.tenant_id', ?, true)", (tenant_b,))
            assert db.execute("SELECT id FROM credentials WHERE tenant=?", (tenant_b,)).fetchone() is None
            role = db.execute(
                "SELECT r.rolsuper,r.rolbypassrls,pg_has_role(current_user,'trustrefund_migrator','MEMBER') AS can_migrate "
                "FROM pg_roles r WHERE r.rolname=current_user"
            ).fetchone()
            assert role == {"rolsuper": False, "rolbypassrls": False, "can_migrate": False}
            table = db.execute(
                "SELECT c.relforcerowsecurity,pg_get_userbyid(c.relowner) AS owner "
                "FROM pg_class c WHERE c.oid='public.tenants'::regclass"
            ).fetchone()
            assert table == {"relforcerowsecurity": True, "owner": "trustrefund_migrator"}

        with tenant_scope(tenant_a), closing(connect(None)) as db, pytest.raises(InsufficientPrivilege):
            db.execute("SET ROLE trustrefund_migrator")

        with tenant_scope(None), closing(connect(None)) as db:
            assert db.execute("SELECT id FROM tenants").fetchall() == []
            with pytest.raises(InsufficientPrivilege):
                db.execute("INSERT INTO tenants(id) VALUES (?)", (tenant_a,))

        with pytest.raises(ValueError), tenant_scope("invalid/tenant"):
            pass

        with tenant_scope(tenant_a), closing(connect(None)) as db, pytest.raises(InsufficientPrivilege):
            db.execute(
                "INSERT INTO approvals(id,tenant,requester,payload_digest,expires,state) "
                "VALUES (?,?,?,?,?,'pending')",
                (str(uuid4()), tenant_b, "operator", "a" * 64, 2_000_000_000),
            )
    finally:
        for tenant in (tenant_a, tenant_b):
            with tenant_scope(tenant), closing(connect(None)) as db:
                db.execute("DELETE FROM credentials WHERE tenant=?", (tenant,))
                db.execute("DELETE FROM tenants WHERE id=?", (tenant,))
                db.commit()


@pytest.mark.anyio
async def test_checkpoint_rows_are_scoped_by_authenticated_tenant(rls_database):
    from langgraph.graph import END, START, StateGraph
    from typing_extensions import TypedDict

    from app.checkpoints import tenant_postgres_checkpointer

    class State(TypedDict):
        count: int

    async def increment(state: State) -> State:
        return {"count": state["count"] + 1}

    tenant_a, tenant_b = f"cpa-{uuid4().hex[:12]}", f"cpb-{uuid4().hex[:12]}"
    thread_id = json.dumps([tenant_a, "synthetic", str(uuid4())], separators=(",", ":"))
    config = {"configurable": {"thread_id": thread_id}}
    builder = StateGraph(State)
    builder.add_node("increment", increment)
    builder.add_edge(START, "increment")
    builder.add_edge("increment", END)
    async with tenant_postgres_checkpointer(tenant_a) as saver_a:
        graph_a = builder.compile(checkpointer=saver_a)
        await graph_a.ainvoke({"count": 1}, config)
    async with tenant_postgres_checkpointer(tenant_b) as saver_b:
        graph_b = builder.compile(checkpointer=saver_b)
        snapshot = await graph_b.aget_state(config)
        assert snapshot.values == {}
    async with tenant_postgres_checkpointer(tenant_a) as saver_a:
        await saver_a.adelete_thread(thread_id)


def anyio_backend():
    return "asyncio"
