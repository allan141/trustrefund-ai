import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import security, workspace
from app.schemas import ChatResponse
from test_phase_zero import app


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = security.AccessStore(Path(directory.name) / "access.sqlite3")
        env = patch.dict(os.environ, {"TRUSTREFUND_SECURITY_DB": str(self.store.path)})
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def credentials(self, tenant, subject, role, scope):
        _, token = self.store.issue(tenant, subject, role, {scope}, 300)
        return {"Authorization": f"Bearer {token}"}

    def test_claim_snapshots_are_private_to_their_subject_and_tenant(self):
        owner = security.Principal("alpha", "owner", frozenset({"claims:read"}))
        workspace.record_claim(owner, "synthetic-session", ChatResponse(
            resposta="Synthetic conversation text", decisao="NEGADO", regras_aplicadas=["ART-43"],
        ))
        headers = self.credentials("alpha", "owner", "operator", "claims:read")
        profile = self.client.get("/workspace/v1/me", headers=headers).json()
        self.assertEqual(profile, {"tenant": "alpha", "subject": "owner", "scopes": ["claims:read"]})
        response = self.client.get("/workspace/v1/claims", headers=headers)
        self.assertEqual(response.json()[0]["decisao"], "NEGADO")
        self.assertNotIn("Synthetic conversation text", response.text)
        for tenant, subject in (("alpha", "other"), ("beta", "owner")):
            foreign = self.credentials(tenant, subject, "operator", "claims:read")
            self.assertEqual(self.client.get("/workspace/v1/claims", headers=foreign).json(), [])

    def test_rejection_requires_separation_and_prevents_execution(self):
        operator = security.Principal("alpha", "owner", frozenset({"protocol:request"}))
        digest = "a" * 64
        key = self.store.request_approval(operator, digest)
        path = f"/security/approvals/{key}/reject"
        body = {"payload_digest": digest}
        for tenant, subject in (("alpha", "owner"), ("beta", "analyst")):
            headers = self.credentials(tenant, subject, "analyst", "protocol:approve")
            self.assertEqual(self.client.put(path, json=body, headers=headers).status_code, 404)
        headers = self.credentials("alpha", "analyst", "analyst", "protocol:approve")
        self.assertEqual(self.client.put(path, json=body, headers=headers).json(), {"status": "rejected"})
        self.assertEqual(self.client.get("/security/approvals", headers=headers).json(), [])
        self.assertEqual(self.client.put(path.removesuffix("/reject"), json=body, headers=headers).status_code, 404)

    def test_explicit_closure_clears_only_the_callers_checkpoint_without_model(self):
        headers = self.credentials("alpha", "owner", "operator", "chat:run")
        with patch("app.main.graph.ainvoke", new_callable=AsyncMock) as graph, \
             patch("app.main.checkpointer.adelete_thread", new_callable=AsyncMock) as delete:
            for message in ("quero encerrar a conversa.", "Não preciso de mais nada."):
                response = self.client.post("/chat", headers=headers, json={"session_id": "shared", "mensagem": message})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["X-Conversation-Closed"], "true")
                self.assertIsNone(response.json()["decisao"])
                self.assertIn("Conversa encerrada", response.json()["resposta"])
            graph.assert_not_awaited()
            self.assertEqual(delete.await_args_list[0].args, ('["alpha","owner","shared"]',))
            self.assertEqual(delete.await_args_list[1].args, delete.await_args_list[0].args)

    def test_resubmitted_finalized_attachment_has_no_second_decision(self):
        headers = self.credentials("alpha", "owner", "operator", "chat:run")
        attachment = {"filename": "fixture.pdf", "mime_type": "application/pdf", "base64": "c3ludGhldGlj"}
        state = SimpleNamespace(values={"decisao": "APROVADO", "anexo_atual": attachment})
        with patch("app.main.graph.aget_state", new=AsyncMock(return_value=state)) as checkpoint, \
             patch("app.main.graph.ainvoke", new_callable=AsyncMock) as graph:
            reply = self.client.post("/chat", headers=headers, json={
                "session_id": "shared", "mensagem": "Reenvio do comprovante", "anexo": attachment,
            })
        self.assertEqual(reply.status_code, 200)
        self.assertIsNone(reply.json()["decisao"])
        self.assertIsNone(reply.json()["valor_reembolso_brl"])
        self.assertEqual(checkpoint.await_args.args[0]["configurable"]["thread_id"], '["alpha","owner","shared"]')
        graph.assert_not_awaited()
