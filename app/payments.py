"""Opt-in synthetic commerce with the x402 v2 HTTP envelope."""

from __future__ import annotations

import base64
import binascii
import json
import os
import time
from contextlib import closing
from pathlib import Path
from typing import Annotated, Literal, Protocol
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from app.database import configured_database_url, ensure_tenant, postgres_configured
from app.database import connect as database_connect
from app.security import Principal, require, security_event

PATH = "/commerce/v1/synthetic-verification"
NETWORK = "trustrefund:simulation"
HOLD_SECONDS = 120
REQUIREMENT = {
    "scheme": "trustrefund-simulation", "network": NETWORK, "amount": "1",
    "asset": "SIMULATED_CREDIT", "payTo": "trustrefund-demo", "maxTimeoutSeconds": HOLD_SECONDS,
    "extra": {"simulation": True},
}
RESOURCE = {
    "url": "http://127.0.0.1:8000" + PATH,
    "description": "Synthetic document required-field verification",
    "mimeType": "application/json",
}
BADGE = "https://agent-registry-mcp.concordium.com/v1/check-badge/JyP9YeEngjHhvMPUu2xn9?network=testnet"
FIXTURES = {"complete": {"document_type", "date", "total"}, "missing-total": {"document_type", "date"}}


class VerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fixture: Literal["complete", "missing-total"]


def encode(value: dict) -> str:
    return base64.b64encode(json.dumps(value, separators=(",", ":")).encode()).decode()


def decode(value: str) -> dict:
    try:
        if len(value) > 4096:
            raise ValueError
        envelope = json.loads(base64.b64decode(value, validate=True).decode("utf-8"))
        if not isinstance(envelope, dict):
            raise TypeError
        return envelope
    except (ValueError, TypeError, binascii.Error, RecursionError):
        raise HTTPException(400, "Invalid payment envelope.") from None


class PaymentUnavailable(RuntimeError):
    """The payment provider could not determine the proof status."""


class PaymentVerifier(Protocol):
    def verify(self, envelope: dict, quote_id: str) -> bool: ...


class SimulationVerifier:
    def verify(self, envelope: dict, quote_id: str) -> bool:
        return (
            envelope.get("x402Version") == 2
            and envelope.get("resource") == RESOURCE
            and envelope.get("accepted") == REQUIREMENT
            and envelope.get("payload") == {"simulationQuote": quote_id}
        )


class QuoteStore:
    def __init__(self, path: Path | None):
        self.path = path
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        if not postgres_configured():
            with closing(self.connect()) as db:
                db.executescript(
                    """CREATE TABLE IF NOT EXISTS tenants (
                       id TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                       CREATE TABLE IF NOT EXISTS commerce_quotes (
                       id TEXT PRIMARY KEY, tenant TEXT NOT NULL, subject TEXT NOT NULL, request_id TEXT NOT NULL,
                       fixture TEXT NOT NULL, expires INTEGER NOT NULL, state TEXT NOT NULL,
                       UNIQUE(tenant,subject,request_id),
                       FOREIGN KEY (tenant) REFERENCES tenants(id) ON DELETE CASCADE);"""
                )
                db.execute("CREATE INDEX IF NOT EXISTS ix_commerce_quotes_tenant_state_expiry ON commerce_quotes(tenant,state,expires)")

    def connect(self, tenant: str | None = None):
        return database_connect(self.path, timeout=5, tenant=tenant)

    def quote(self, principal: Principal, request_id: UUID, fixture: str):
        with closing(self.connect(tenant=principal.tenant)) as db:
            ensure_tenant(db, principal.tenant)
            db.execute(
                """INSERT INTO commerce_quotes VALUES (?,?,?,?,?,?,'pending')
                   ON CONFLICT(tenant,subject,request_id) DO NOTHING""",
                (str(uuid4()), principal.tenant, principal.subject, str(request_id), fixture,
                 int(time.time()) + HOLD_SECONDS),
            )
            row = db.execute(
                "SELECT * FROM commerce_quotes WHERE tenant=? AND subject=? AND request_id=?",
                (principal.tenant, principal.subject, str(request_id)),
            ).fetchone()
            db.commit()
        if row["fixture"] != fixture:
            raise HTTPException(409, "Idempotency key is already bound to a different fixture.")
        return row

    def approve(self, principal: Principal, quote_id: UUID) -> None:
        with closing(self.connect(tenant=principal.tenant)) as db:
            now = int(time.time())
            cursor = db.execute(
                """UPDATE commerce_quotes SET state='approved'
                   WHERE id=? AND tenant=? AND subject<>? AND state IN ('pending','approved') AND expires>?
                   RETURNING id""",
                (str(quote_id), principal.tenant, principal.subject, now),
            )
            if cursor.fetchone():
                db.commit()
                return
            row = db.execute(
                "SELECT state FROM commerce_quotes WHERE id=? AND tenant=? AND subject<>?",
                (str(quote_id), principal.tenant, principal.subject),
            ).fetchone()
            if row and row["state"] == "settled":
                return
            if not row:
                raise HTTPException(404, "Simulation quote not found.")
            raise HTTPException(409, "Simulation quote expired or changed.")

    def settle(self, quote_id: str, tenant: str) -> Literal["settled", "pending", "expired"]:
        with closing(self.connect(tenant=tenant)) as db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            updated = db.execute(
                """UPDATE commerce_quotes SET state='settled'
                   WHERE id=? AND tenant=? AND state='approved' AND expires>? RETURNING id""",
                (quote_id, tenant, now),
            ).fetchone()
            if updated:
                db.commit()
                return "settled"
            row = db.execute("SELECT state,expires FROM commerce_quotes WHERE id=? AND tenant=?",
                             (quote_id, tenant)).fetchone()
            if row and row["state"] == "settled":
                db.commit()
                return "settled"
            db.rollback()
            if not row or row["expires"] <= now:
                return "expired"
            return "pending"


def provider() -> PaymentVerifier:
    return SimulationVerifier()


def store() -> QuoteStore:
    if os.getenv("TRUSTREFUND_PAYMENTS_MODE") != "simulation":
        raise HTTPException(404, "Synthetic commerce is disabled.")
    path = os.getenv("TRUSTREFUND_PAYMENTS_DB")
    if not path and not configured_database_url():
        raise HTTPException(503, "Synthetic commerce is unavailable.")
    return QuoteStore(Path(path) if path else None)


def challenge(quote_id: str, expires: int, reason: str) -> JSONResponse:
    envelope = {
        "x402Version": 2, "error": reason, "resource": RESOURCE, "accepts": [REQUIREMENT],
        "extensions": {"trustrefund-simulation": {"quoteId": quote_id, "expiresAt": expires}},
    }
    return JSONResponse(
        status_code=402, content={"mode": "simulation", "detail": reason},
        headers={"Payment-Required": encode(envelope), "Cache-Control": "no-store"},
    )


router = APIRouter(tags=["synthetic commerce"])


@router.post(PATH)
def verify_fixture(
    request: VerificationRequest,
    principal: Annotated[Principal, Depends(require("commerce:consume"))],
    quotes: Annotated[QuoteStore, Depends(store)],
    verifier: Annotated[PaymentVerifier, Depends(provider)],
    operation: Annotated[UUID, Header(alias="Idempotency-Key")],
    proof: Annotated[str | None, Header(alias="Payment-Signature")] = None,
):
    quote = quotes.quote(principal, operation, request.fixture)
    quote_id, expires = quote["id"], quote["expires"]
    if quote["state"] != "settled" and expires <= int(time.time()):
        raise HTTPException(409, "Simulation quote expired. Use a new idempotency key.")
    if not proof:
        return challenge(quote_id, expires, "Simulation payment proof required.")
    envelope = decode(proof)
    try:
        valid = verifier.verify(envelope, quote_id)
    except PaymentUnavailable:
        raise HTTPException(503, "Payment verifier unavailable.") from None
    if not valid:
        return challenge(quote_id, expires, "Invalid simulation payment proof.")
    state = quotes.settle(quote_id, principal.tenant)
    if state == "expired":
        raise HTTPException(409, "Simulation quote expired. Use a new idempotency key.")
    if state == "pending":
        return challenge(quote_id, expires, "Manual simulation approval required.")
    missing = sorted(FIXTURES["complete"] - FIXTURES[request.fixture])
    receipt = {"success": True, "transaction": f"sim:{quote_id}", "network": NETWORK}
    return JSONResponse(
        {"mode": "simulation", "fixture": request.fixture, "valid": not missing, "missing_fields": missing,
         "seller_registry_badge": BADGE},
        headers={"Payment-Response": encode(receipt), "Cache-Control": "no-store"},
    )


@router.put("/commerce/v1/simulation/quotes/{quote_id}/approve")
def approve_quote(
    quote_id: UUID,
    principal: Annotated[Principal, Depends(require("commerce:approve"))],
    quotes: Annotated[QuoteStore, Depends(store)],
):
    quotes.approve(principal, quote_id)
    security_event("commerce_simulation_approval", "success")
    return JSONResponse({"mode": "simulation", "quote_id": str(quote_id)}, headers={"Cache-Control": "no-store"})
