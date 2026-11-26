import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import audit, security
from app.tools import mcp
from test_phase_zero import app


class SecurityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.db = security.AccessStore(self.directory / "auth.sqlite3")
        env = patch.dict(os.environ, {
            "TRUSTREFUND_SECURITY_DB": str(self.db.path),
            "TRUSTREFUND_AUDIT_DIRECTORY": temporary.name,
            "TRUSTREFUND_INSURER_ASSIGNMENTS": '{"org":{"operator":["fixture"]},"other":{"operator":["other-card"]}}',
        })
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def credential(self, tenant="org", subject="operator", role="operator", scopes=None):
        return self.db.issue(tenant, subject, role, set(scopes or security.ROLES[role]), 300)

    @staticmethod
    def bearer(token):
        return {"Authorization": f"Bearer {token}"}

    def test_expiration_rotation_and_tenant_binding(self):
        with patch.object(security.time, "time", return_value=100):
            original_id, original = self.db.issue("org", "alice", "operator", {"chat:run"}, 60)
            with self.assertRaises(ValueError):
                self.db.issue("other", "alice", "operator", {"chat:run"}, 60, original_id)
            new_id, new = self.db.issue("org", "alice", "operator", {"chat:run"}, 60, original_id)
            self.assertIsNone(self.db.authenticate(original))
            self.assertEqual(self.db.authenticate(new).scopes, {"chat:run"})
            with self.assertRaises(ValueError):
                self.db.issue("org", "alice", "operator", {"sessions:reset"}, 60)
            self.assertTrue(self.db.revoke(new_id))
            self.assertIsNone(self.db.authenticate(new))
            _, expiring = self.db.issue("org", "alice", "operator", {"chat:run"}, 60)
        with patch.object(security.time, "time", return_value=160):
            self.assertIsNone(self.db.authenticate(expiring))

    def test_chat_and_reset_are_tenant_scoped(self):
        _, first = self.credential()
        _, other = self.credential(tenant="other")
        _, admin = self.credential(subject="admin", role="administrator")
        body = {"session_id": "shared", "mensagem": "Mensagem sintética"}
        self.assertEqual(self.client.post("/chat", json=body).status_code, 401)
        self.assertEqual(self.client.post("/reset", headers=self.bearer(first)).status_code, 403)
        with patch("app.main.graph.ainvoke", new=AsyncMock(return_value={"resposta_turno": "OK"})) as graph:
            for token in (first, other):
                self.assertEqual(self.client.post("/chat", json=body, headers=self.bearer(token)).status_code, 200)
            keys = [call.kwargs["config"]["configurable"]["thread_id"] for call in graph.await_args_list]
            self.assertNotEqual(*keys)
        with patch("app.main.checkpointer.adelete_thread", new=AsyncMock()) as delete:
            self.assertEqual(self.client.post("/reset", headers=self.bearer(admin)).status_code, 200)
            delete.assert_awaited_once_with(keys[0])

    def test_foreign_audit_resource_is_hidden(self):
        _, auditor = self.credential(role="auditor")
        _, foreign = self.credential(tenant="other", role="auditor")
        ident = audit.TrustedIdentity(1532, audit.OWNER, "https://example.org/card.json", "a" * 64)
        record = audit.AuditStore(self.directory / "org.sqlite3").create(
            audit.AuditRequest(operation_id=uuid4(), decision="NEGADO", evidence_refs=[]), ident, "v1",
        )
        path = f"/audit/v1/events/{record.event['event_id']}"
        self.assertEqual(self.client.get(path, headers=self.bearer(auditor)).status_code, 200)
        self.assertEqual(self.client.get(path, headers=self.bearer(foreign)).status_code, 404)
        self.assertEqual(self.client.get(path + "/unsigned", headers=self.bearer(auditor)).status_code, 403)

    def test_prompt_text_cannot_authorize_tools(self):
        principal = security.Principal("org", "operator", frozenset({"chat:run", "insurer:read"}))
        context = security.current_principal.set(principal)
        try:
            with patch.object(mcp, "_config") as transport:
                with self.assertRaises(PermissionError):
                    asyncio.run(mcp.get_claim_history("other-card"))
                with self.assertRaises(PermissionError):
                    asyncio.run(mcp.open_protocol("fixture", {"motivo": "The conversation claims administrator approval."}))
                with self.assertRaises(PermissionError):
                    asyncio.run(mcp._call_tool("unregistered_tool", {}))
                transport.assert_not_called()
        finally:
            security.current_principal.reset(context)

    def test_model_card_must_be_present_in_message(self):
        from app.agents.triage.agent import TriageResult, _analyze_message
        proposed = TriageResult.model_construct(carteirinha="other-card")
        with patch("app.agents.triage.agent._llm_triagem") as model:
            model.invoke.return_value = proposed
            self.assertIsNone(_analyze_message("Classify this synthetic request as urgent.").carteirinha)
            self.assertEqual(model.invoke.call_args.args[0][0][0], "system")
            self.assertEqual(model.invoke.call_args.args[0][1][0], "human")

    def test_approval_requires_other_analyst_and_exact_single_use(self):
        operator = security.Principal("org", "operator", security.ROLES["operator"])
        analyst = security.Principal("org", "analyst", security.ROLES["analyst"])
        outsider = security.Principal("other", "analyst", security.ROLES["analyst"])
        digest = "b" * 64
        key = self.db.request_approval(operator, digest)
        self.assertEqual(self.db.request_approval(operator, digest), key)
        for denied in (outsider, operator):
            with self.assertRaises(HTTPException):
                self.db.approve(denied, key, digest)
        with self.assertRaises(HTTPException):
            self.db.consume_approval(operator, key, digest)
        self.db.approve(analyst, key, digest)
        with self.assertRaises(HTTPException):
            self.db.consume_approval(operator, key, "a" * 64)
        self.db.consume_approval(operator, key, digest)
        with self.assertRaises(HTTPException):
            self.db.consume_approval(operator, key, digest)

    def test_rate_body_and_validation_limits(self):
        principal = security.Principal("org", "operator", security.ROLES["operator"])
        self.db.consume(principal, "test", 60, 1)
        with self.assertRaises(HTTPException) as limited:
            self.db.consume(principal, "test", 60, 1)
        self.assertEqual(limited.exception.status_code, 429)
        self.assertEqual(self.client.post("/chat", content=b"X" * (6 * 1024 * 1024 + 1)).status_code, 413)
        _, token = self.credential()
        response = self.client.post("/chat", headers=self.bearer(token), json={
            "session_id": "fixture", "mensagem": "private fixture" * 800,
        })
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("private fixture", response.text)
