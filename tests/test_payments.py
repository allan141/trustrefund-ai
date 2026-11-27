import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import payments
from app.security import AccessStore


class CommerceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name)
        access = AccessStore(path / "auth.sqlite3")
        env = patch.dict("os.environ", {"TRUSTREFUND_PAYMENTS_MODE": "simulation",
                                       "TRUSTREFUND_PAYMENTS_DB": str(path / "commerce.sqlite3"),
                                       "TRUSTREFUND_SECURITY_DB": str(access.path)})
        env.start()
        self.addCleanup(env.stop)
        app = FastAPI()
        app.include_router(payments.router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.operation = str(uuid4())
        self.consumer = self.headers(access, "alpha", "buyer", "consumer", "commerce:consume")
        self.approver = self.headers(access, "alpha", "reviewer", "commerce_approver", "commerce:approve")
        self.foreign = self.headers(access, "beta", "reviewer", "commerce_approver", "commerce:approve")
        self.other_buyer = self.headers(access, "beta", "buyer", "consumer", "commerce:consume")
        self.same_subject_approver = self.headers(access, "alpha", "buyer", "commerce_approver", "commerce:approve")

    @staticmethod
    def headers(access, tenant, subject, role, scope):
        _, token = access.issue(tenant, subject, role, {scope}, 300)
        return {"Authorization": f"Bearer {token}"}

    def request(self, auth=None, proof=None, fixture="missing-total"):
        headers = {**(self.consumer if auth is None else auth), "Idempotency-Key": self.operation}
        if proof is not None:
            headers["Payment-Signature"] = proof
        return self.client.post(payments.PATH, json={"fixture": fixture}, headers=headers)

    def obtain(self):
        response = self.request()
        self.assertEqual(response.status_code, 402)
        offer = payments.decode(response.headers["Payment-Required"])
        self.assertEqual(offer["x402Version"], 2)
        quote = offer["extensions"]["trustrefund-simulation"]["quoteId"]
        return quote, payments.encode({"x402Version": 2, "resource": offer["resource"],
                                       "accepted": offer["accepts"][0], "payload": {"simulationQuote": quote}})

    def approve(self, quote, auth=None):
        return self.client.put(f"/commerce/v1/simulation/quotes/{quote}/approve",
                               headers=self.approver if auth is None else auth)

    def test_valid_payment_and_concurrent_idempotency(self):
        quote, proof = self.obtain()
        self.assertEqual(self.request(proof=proof).status_code, 402)
        self.assertEqual(self.approve(quote).status_code, 200)
        with ThreadPoolExecutor(max_workers=4) as workers:
            replies = list(workers.map(lambda _: self.request(proof=proof), range(4)))
        for response in replies:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["missing_fields"], ["total"])
            self.assertEqual(payments.decode(response.headers["Payment-Response"])["transaction"], f"sim:{quote}")
        self.assertEqual(self.request(proof=proof, fixture="complete").status_code, 409)
        self.operation = str(uuid4())
        self.assertEqual(self.request(proof=proof).status_code, 402)

    def test_expiry(self):
        quote, proof = self.obtain()
        with patch("app.payments.time.time", return_value=payments.time.time() + payments.HOLD_SECONDS + 1):
            self.assertEqual(self.approve(quote).status_code, 409)
            self.assertEqual(self.request(proof=proof).status_code, 409)

    def test_access_and_isolation(self):
        self.assertEqual(self.request(auth={}).status_code, 401)
        self.assertEqual(self.request(auth=self.approver).status_code, 403)
        quote, proof = self.obtain()
        self.assertEqual(self.approve(quote, self.foreign).status_code, 404)
        self.assertEqual(self.approve(quote, self.same_subject_approver).status_code, 404)
        self.assertEqual(self.approve(quote, self.consumer).status_code, 403)
        self.assertEqual(self.approve(quote).status_code, 200)
        self.assertEqual(self.request(auth=self.other_buyer, proof=proof).status_code, 402)

    def test_invalid_and_disabled(self):
        self.assertEqual(self.request(proof="not-base64").status_code, 400)
        self.assertEqual(self.request(proof=payments.encode({"network": "different"})).status_code, 402)
        with patch.dict("os.environ", {"TRUSTREFUND_PAYMENTS_MODE": "disabled"}):
            self.assertEqual(self.request().status_code, 404)

    def test_unavailable_leaves_approval_recoverable(self):
        quote, proof = self.obtain()
        self.assertEqual(self.approve(quote).status_code, 200)
        with patch.object(payments.SimulationVerifier, "verify", side_effect=payments.PaymentUnavailable):
            self.assertEqual(self.request(proof=proof).status_code, 503)
        self.assertEqual(self.request(proof=proof).status_code, 200)
