import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
