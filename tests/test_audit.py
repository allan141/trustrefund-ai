import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import audit
from app.security import AccessStore

IDENTITY = audit.TrustedIdentity(1532, audit.OWNER, "https://example.com/agent-card.json", "a" * 64)
TX = "b" * 64


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        directory = Path(self.temp.name)
        self.db = audit.AuditStore(directory / "tenant.sqlite3")
        app = FastAPI()
        app.include_router(audit.router)
        access = AccessStore(directory / "access.sqlite3")
        _, creator = access.issue("tenant", "creator", "operator", {"audit:create"}, 300)
        _, reconciler = access.issue(
            "tenant", "worker", "reconciler", {"audit:pending", "audit:anchor", "audit:verify"}, 300,
        )
        self.reconciler = {"Authorization": f"Bearer {reconciler}"}
        self.client = TestClient(app, headers={"Authorization": f"Bearer {creator}"})
        self.addCleanup(self.client.close)
        env = patch.dict("os.environ", {
            "TRUSTREFUND_SECURITY_DB": str(access.path),
            "TRUSTREFUND_AUDIT_DIRECTORY": str(directory),
            "TRUSTREFUND_AUDIT_RULES_VERSION": "synthetic-v1",
            "TRUSTREFUND_AGENT_TOKEN_ID": "1532",
            "TRUSTREFUND_AGENT_OWNER": IDENTITY.owner,
            "TRUSTREFUND_AGENT_CARD_URI": IDENTITY.uri,
            "TRUSTREFUND_AGENT_CARD_SHA256": IDENTITY.sha256,
        })
        env.start()
        self.addCleanup(env.stop)

    def request(self, **fields):
        return audit.AuditRequest(**({"operation_id": uuid4(), "decision": "NEGADO",
                                     "evidence_refs": ["ART-44", "ART-43"]} | fields))

    def event(self):
        return self.db.create(self.request(), IDENTITY, "synthetic-v1")

    def test_determinism_and_tampering(self):
        record = self.event()
        reordered = dict(reversed(list(record.event.items())))
        self.assertEqual(audit.commitment(reordered, record.opening), record.commitment)
        modified = record.model_copy(update={"event": {**record.event, "decision": "APROVADO"}})
        with self.assertRaises(HTTPException) as error:
            audit.verify_opening(modified)
        self.assertEqual(error.exception.status_code, 409)
        self.assertNotEqual(audit.commitment(record.event, "0" * 64), record.commitment)

    def test_concurrent_idempotency_and_duplicate_hash(self):
        req = self.request()
        with ThreadPoolExecutor(max_workers=4) as pool:
            events = list(pool.map(lambda _: self.db.create(req, IDENTITY, "synthetic-v1"), range(8)))
        self.assertTrue(all(event == events[0] for event in events))
        equivalent = req.model_copy(update={"evidence_refs": ["ART-43", "ART-44", "ART-43"]})
        self.assertEqual(self.db.create(equivalent, IDENTITY, "synthetic-v1"), events[0])
        with self.assertRaises(HTTPException):
            self.db.create(req.model_copy(update={"evidence_refs": []}), IDENTITY, "synthetic-v1")
        first = UUID(events[0].event["event_id"])
        self.db.attach(first, TX)
        self.assertEqual(self.db.attach(first, TX).state, "submitted")
        with self.assertRaises(HTTPException):
            self.db.attach(UUID(self.event().event["event_id"]), TX)

    def test_protection_and_identity(self):
        request = self.request().model_dump(mode="json")
        prefix = "/audit/v1/events"
        self.assertEqual(TestClient(self.client.app).post(prefix, json=request).status_code, 401)
        with patch.object(audit, "check_trust", new=AsyncMock(return_value="revoked")):
            self.assertEqual(self.client.post(prefix, json=request).status_code, 409)
        with patch.object(audit, "check_trust", new=AsyncMock(return_value="unavailable")):
            self.assertEqual(self.client.post(prefix, json=request).status_code, 503)

    def test_recovery_and_finalized_proof(self):
        record = self.event()
        path = f"/audit/v1/events/{record.event['event_id']}"
        with patch.object(audit, "check_trust", new=AsyncMock(return_value="verified")):
            payload = self.client.get(f"{path}/unsigned", headers=self.reconciler).json()
            self.assertEqual(payload["data_hex"], record.commitment)
            self.assertEqual(set(payload), {"data_hex", "network", "sender", "transaction_type"})
            self.assertEqual(self.client.put(f"{path}/receipt", json={"transaction_hash": TX},
                                             headers=self.reconciler).status_code, 200)
            self.assertIn(record.event["event_id"], self.client.get("/audit/v1/pending", headers=self.reconciler).json())
            with patch.object(audit, "read_receipt", side_effect=HTTPException(503)):
                self.assertEqual(self.client.post(f"{path}/verify", headers=self.reconciler).status_code, 503)
            with patch.object(audit, "read_receipt", return_value={"status": "received"}):
                self.assertEqual(self.client.post(f"{path}/verify", headers=self.reconciler).json()["state"], "submitted")
            finalized = {"status": "finalized", "sender": IDENTITY.owner, "hash": TX, "data": record.commitment}
            with patch.object(audit, "read_receipt", return_value=finalized):
                self.assertEqual(self.client.post(f"{path}/verify", headers=self.reconciler).json()["state"], "confirmed")
            self.assertEqual(self.client.get("/audit/v1/pending", headers=self.reconciler).json(), [])

    def test_finalized_wrong_signer_or_commitment(self):
        for field in ("sender", "data"):
            record = self.event()
            tx = (field[0] if field == "data" else "e") * 64
            path = f"/audit/v1/events/{record.event['event_id']}"
            self.client.put(f"{path}/receipt", json={"transaction_hash": tx}, headers=self.reconciler)
            finalized = {"status": "finalized", "sender": IDENTITY.owner, "hash": tx,
                         "data": record.commitment} | {field: "wrong"}
            with (
                patch.object(audit, "check_trust", new=AsyncMock(return_value="verified")),
                patch.object(audit, "read_receipt", return_value=finalized),
            ):
                self.assertEqual(self.client.post(f"{path}/verify", headers=self.reconciler).json()["state"], "rejected")
