"""Private audit events and durable unsigned Testnet handoffs."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from subprocess import CalledProcessError  # nosec B404
from typing import Annotated, Literal
from uuid import UUID, uuid4

import anyio
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing_extensions import TypedDict

from app.database import (
    configured_database_url,
    ensure_tenant,
    integrity_error,
    postgres_configured,
)
from app.database import connect as database_connect
from app.schemas import Decision
from app.security import Principal, require
from app.telemetry import measured
from app.tools.agent_trust import TrustedIdentity, check_trust

DOMAIN = b"TrustRefund AI audit commitment v1\0"
TOKEN_ID = 1532
OWNER = "3UicG1GAQtP4QVsY5ine35QtkjtUftom3JcsxoCTDB2T7kqawd"
HexDigest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
EVIDENCE_PATTERN = r"^ART-[0-9]{1,4}(?:-[A-Z])?$"
Evidence = Annotated[str, StringConstraints(pattern=EVIDENCE_PATTERN)]


def is_evidence_reference(value: str) -> bool:
    return re.fullmatch(EVIDENCE_PATTERN, value) is not None


class DecisionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    evidence_refs: list[Evidence] = Field(max_length=128)


class AuditRequest(DecisionEvidence):
    operation_id: UUID


class AgentBinding(TypedDict):
    network: Literal["testnet"]
    registry: Literal["12802.0"]
    token_id: Literal[1532]
    owner: str
    card_uri: str
    card_sha256: HexDigest


class AuditEvent(TypedDict):
    schema_version: Literal[1]
    event_id: str
    timestamp: str
    rules_version: str
    decision: str
    evidence_refs: list[Evidence]
    agent: AgentBinding


class AuditRecord(BaseModel):
    event: AuditEvent
    opening: HexDigest
    commitment: HexDigest
    state: Literal["awaiting_signature", "submitted", "confirmed", "rejected"]
    transaction_hash: HexDigest | None


class ReceiptRequest(BaseModel):
    transaction_hash: HexDigest


class AuditProofStatus(BaseModel):
    commitment: HexDigest
    state: Literal["awaiting_signature", "submitted", "confirmed", "rejected"]
    transaction_hash: HexDigest | None


class UnsignedAnchor(BaseModel):
    network: Literal["testnet"] = "testnet"
    transaction_type: Literal["registerData"] = "registerData"
    sender: str
    data_hex: HexDigest


def canonical_json(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()


def commitment(event: dict, opening: str) -> str:
    nonce = bytes.fromhex(opening)
    if len(nonce) != 32:
        raise ValueError("An audit opening must contain 32 bytes.")
    return hashlib.sha256(DOMAIN + nonce + canonical_json(event)).hexdigest()


class AuditStore:
    """Persist records and compare-and-set transitions independently of API workers."""

    def __init__(self, path: Path | None, tenant: str = "local"):
        self.path = path
        self.tenant = tenant
        self.shared = postgres_configured()
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        if self.shared:
            with closing(self.connect()) as db:
                ensure_tenant(db, tenant)
                db.commit()
        else:
            with closing(self.connect()) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute(
                    """CREATE TABLE IF NOT EXISTS audit (
                       id TEXT PRIMARY KEY, operation TEXT UNIQUE NOT NULL,
                       fingerprint TEXT NOT NULL, event TEXT NOT NULL, opening TEXT NOT NULL,
                       commitment TEXT UNIQUE NOT NULL, state TEXT NOT NULL,
                       transaction_hash TEXT UNIQUE);"""
                )

    def connect(self):
        return database_connect(self.path, timeout=10, tenant=self.tenant)

    def create(self, request: AuditRequest, identity: TrustedIdentity, rules_version: str) -> AuditRecord:
        facts = {
            "decision": request.decision.value,
            "evidence_refs": sorted(set(request.evidence_refs)),
            "rules_version": rules_version,
            "agent": {"network": "testnet", "registry": "12802.0", "token_id": identity.token_id,
                      "owner": identity.owner, "card_sha256": identity.sha256, "card_uri": identity.uri},
        }
        serialized = canonical_json(facts).decode()
        event_id = str(uuid4())
        event = {
            **facts, "schema_version": 1, "event_id": event_id,
            "timestamp": datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z"),
        }
        opening = secrets.token_hex(32)
        with closing(self.connect()) as db:
            if self.shared:
                db.execute(
                    """INSERT INTO audit
                       (id,tenant,operation,fingerprint,event,opening,commitment,state,transaction_hash,created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 'awaiting_signature', NULL, ?)
                       ON CONFLICT(tenant,operation) DO NOTHING""",
                    (event_id, self.tenant, str(request.operation_id), serialized, canonical_json(event).decode(),
                     opening, commitment(event, opening), event["timestamp"]),
                )
                row = db.execute("SELECT * FROM audit WHERE tenant=? AND operation=?",
                                 (self.tenant, str(request.operation_id))).fetchone()
            else:
                db.execute(
                    """INSERT INTO audit VALUES (?, ?, ?, ?, ?, ?, 'awaiting_signature', NULL)
                       ON CONFLICT(operation) DO NOTHING""",
                    (event_id, str(request.operation_id), serialized, canonical_json(event).decode(),
                     opening, commitment(event, opening)),
                )
                row = db.execute("SELECT * FROM audit WHERE operation=?", (str(request.operation_id),)).fetchone()
            db.commit()
        if row["fingerprint"] != serialized:
            raise HTTPException(409, "Operation ID already belongs to different audit facts.")
        return self.record(row)

    @staticmethod
    def record(row) -> AuditRecord:
        if row is None:
            raise HTTPException(404, "Audit record not found.")
        return AuditRecord(event=json.loads(row["event"]), opening=row["opening"], commitment=row["commitment"],
                           state=row["state"], transaction_hash=row["transaction_hash"])

    def get(self, event_id: UUID) -> AuditRecord:
        with closing(self.connect()) as db:
            if self.shared:
                row = db.execute("SELECT * FROM audit WHERE tenant=? AND id=?",
                                 (self.tenant, str(event_id))).fetchone()
            else:
                row = db.execute("SELECT * FROM audit WHERE id=?", (str(event_id),)).fetchone()
        return self.record(row)

    def attach(self, event_id: UUID, tx_hash: str) -> AuditRecord:
        try:
            with closing(self.connect()) as db:
                if self.shared:
                    db.execute(
                        """UPDATE audit SET transaction_hash=?, state='submitted'
                           WHERE tenant=? AND id=? AND state='awaiting_signature'""",
                        (tx_hash, self.tenant, str(event_id)),
                    )
                else:
                    db.execute(
                        """UPDATE audit SET transaction_hash=?, state='submitted'
                           WHERE id=? AND state='awaiting_signature'""", (tx_hash, str(event_id)),
                    )
                db.commit()
        except Exception as error:
            if not integrity_error(error):
                raise
            raise HTTPException(409, "Transaction already belongs to an audit record.") from None
        current = self.get(event_id)
        if current.transaction_hash != tx_hash:
            raise HTTPException(409, "A different transaction is already attached.")
        return current

    def resolve(self, event_id: UUID, tx_hash: str, state: str) -> AuditRecord:
        with closing(self.connect()) as db:
            if self.shared:
                db.execute("UPDATE audit SET state=? WHERE tenant=? AND id=? AND transaction_hash=? AND state='submitted'",
                           (state, self.tenant, str(event_id), tx_hash))
            else:
                db.execute("UPDATE audit SET state=? WHERE id=? AND transaction_hash=? AND state='submitted'",
                           (state, str(event_id), tx_hash))
            db.commit()
        return self.get(event_id)

    def pending(self, limit: int, after: UUID | None) -> list[UUID]:
        with closing(self.connect()) as db:
            if self.shared:
                rows = db.execute(
                    "SELECT id FROM audit WHERE tenant=? AND state='submitted' AND id>? ORDER BY id LIMIT ?",
                    (self.tenant, str(after) if after else "", limit),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT id FROM audit WHERE state='submitted' AND id>? ORDER BY id LIMIT ?",
                    (str(after) if after else "", limit),
                ).fetchall()
        return [UUID(row["id"]) for row in rows]

    def summaries(self) -> list[dict]:
        with closing(self.connect()) as db:
            if self.shared:
                rows = db.execute(
                    "SELECT id,event,state,commitment,transaction_hash FROM audit "
                    "WHERE tenant=? ORDER BY created_at DESC,id DESC LIMIT 100", (self.tenant,),
                )
            else:
                rows = db.execute("SELECT id,event,state,commitment,transaction_hash FROM audit ORDER BY rowid DESC LIMIT 100")
            return [{"event_id": row["id"], "state": row["state"], "commitment": row["commitment"],
                     "transaction_hash": row["transaction_hash"], "timestamp": json.loads(row["event"])["timestamp"]}
                    for row in rows]


def deployed_identity() -> TrustedIdentity:
    try:
        identity = TrustedIdentity(int(os.environ["TRUSTREFUND_AGENT_TOKEN_ID"]),
                                   os.environ["TRUSTREFUND_AGENT_OWNER"],
                                   os.environ["TRUSTREFUND_AGENT_CARD_URI"],
                                   os.environ["TRUSTREFUND_AGENT_CARD_SHA256"])
        if (identity.token_id, identity.owner) != (TOKEN_ID, OWNER):
            raise ValueError
        return identity
    except (KeyError, ValueError):
        raise HTTPException(503, "Audit identity is unavailable.") from None


async def verify_identity(identity: TrustedIdentity) -> None:
    status = await check_trust(identity)
    if status != "verified":
        raise HTTPException(503 if status == "unavailable" else 409, f"Audit identity check failed ({status}).")


def store(response: Response, principal: Principal) -> AuditStore:
    response.headers["Cache-Control"] = "no-store"
    if configured_database_url():
        return AuditStore(None, tenant=principal.tenant)
    directory = os.getenv("TRUSTREFUND_AUDIT_DIRECTORY")
    if not directory:
        raise HTTPException(503, "Audit storage is unavailable.")
    return AuditStore(Path(directory) / f"{principal.tenant}.sqlite3", tenant=principal.tenant)


def tenant_storage(scope: str):
    def dependency(response: Response, principal: Principal = Depends(require(scope))):  # noqa: B008 - FastAPI dependency factory
        return store(response, principal)
    return dependency


async def audit_context() -> tuple[TrustedIdentity, str]:
    identity = deployed_identity()
    rules = os.getenv("TRUSTREFUND_AUDIT_RULES_VERSION", "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", rules):
        raise HTTPException(503, "Audit rules version is unavailable.")
    await verify_identity(identity)
    return identity, rules


router = APIRouter(prefix="/audit/v1", tags=["audit"])


@router.post("/events", response_model=AuditRecord)
async def create_event(request: AuditRequest, db: Annotated[AuditStore, Depends(tenant_storage("audit:create"))]):
    identity, rules = await audit_context()
    return await anyio.to_thread.run_sync(db.create, request, identity, rules)


@router.get("/pending", response_model=list[UUID])
def pending(db: Annotated[AuditStore, Depends(tenant_storage("audit:pending"))],
            limit: int = 100, after: UUID | None = None):
    if not 1 <= limit <= 1000:
        raise HTTPException(422, "Limit must be between 1 and 1000.")
    return db.pending(limit, after)


@router.get("/events")
def list_events(db: Annotated[AuditStore, Depends(tenant_storage("audit:read"))]):
    return db.summaries()


@router.get("/events/{event_id}", response_model=AuditRecord)
def get_event(event_id: UUID, db: Annotated[AuditStore, Depends(tenant_storage("audit:read"))]):
    return db.get(event_id)


def verify_opening(record: AuditRecord) -> None:
    if not hmac.compare_digest(commitment(record.event, record.opening), record.commitment):
        raise HTTPException(409, "Audit opening does not match its commitment.")


@router.get("/events/{event_id}/unsigned", response_model=UnsignedAnchor)
async def unsigned(event_id: UUID, db: Annotated[AuditStore, Depends(tenant_storage("audit:anchor"))]):
    record = await anyio.to_thread.run_sync(db.get, event_id)
    verify_opening(record)
    identity = deployed_identity()
    binding = record.event["agent"]
    if (binding["owner"], binding["token_id"], binding["card_sha256"], binding["card_uri"]) != (
        identity.owner, identity.token_id, identity.sha256, identity.uri
    ):
        raise HTTPException(409, "The event identity differs from the deployment identity.")
    await verify_identity(identity)
    if record.state != "awaiting_signature":
        raise HTTPException(409, "An anchor attempt is already attached.")
    return UnsignedAnchor(sender=identity.owner, data_hex=record.commitment)


@router.put("/events/{event_id}/receipt", response_model=AuditProofStatus)
def attach_receipt(event_id: UUID, receipt: ReceiptRequest,
                   db: Annotated[AuditStore, Depends(tenant_storage("audit:anchor"))]):
    return db.attach(event_id, receipt.transaction_hash)


@measured("dependency", "concordium_testnet_node")
async def read_receipt(tx_hash: str) -> dict:
    verifier = Path(__file__).resolve().parents[1] / "audit-chain" / "receipt.mjs"
    try:
        with anyio.fail_after(20):
            result = await anyio.run_process(["node", str(verifier), tx_hash])
        return json.loads(result.stdout)
    except (OSError, TimeoutError, ValueError, CalledProcessError):
        raise HTTPException(503, "Testnet receipt lookup is unavailable.") from None


@router.post("/events/{event_id}/verify", response_model=AuditProofStatus)
async def verify(event_id: UUID, db: Annotated[AuditStore, Depends(tenant_storage("audit:verify"))]):
    record = await anyio.to_thread.run_sync(db.get, event_id)
    verify_opening(record)
    if not record.transaction_hash or record.state == "rejected":
        return record
    identity = deployed_identity()
    await verify_identity(identity)
    binding = record.event["agent"]
    if binding != {"network": "testnet", "registry": "12802.0", "token_id": identity.token_id,
                   "owner": identity.owner, "card_uri": identity.uri, "card_sha256": identity.sha256}:
        raise HTTPException(409, "Audit identity is no longer verifiable against the deployment pins.")
    receipt = await read_receipt(record.transaction_hash)
    if receipt.get("status") != "finalized":
        if record.state == "confirmed":
            raise HTTPException(503, "Finality could not be reverified.")
        return record
    valid = (receipt.get("hash"), receipt.get("sender"), receipt.get("data")) == (
        record.transaction_hash, identity.owner, record.commitment
    )
    if record.state == "confirmed" and not valid:
        raise HTTPException(409, "Finalized proof no longer matches the stored receipt.")
    return await anyio.to_thread.run_sync(
        db.resolve, event_id, record.transaction_hash, "confirmed" if valid else "rejected"
    )
