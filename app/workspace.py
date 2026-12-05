"""Minimal read models for the authenticated workspace."""

import json
from contextlib import closing
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.audit import is_evidence_reference
from app.database import ensure_tenant, postgres_configured
from app.schemas import ChatResponse
from app.security import Principal, access_store, require

router = APIRouter(prefix="/workspace/v1", tags=["workspace"])


def claim_connection(principal: Principal):
    db = access_store().connect(tenant=principal.tenant)
    if not postgres_configured():
        db.execute(
            """CREATE TABLE IF NOT EXISTS workspace_claims (
                tenant TEXT NOT NULL, subject TEXT NOT NULL, session TEXT NOT NULL,
                updated_at TEXT NOT NULL, snapshot TEXT NOT NULL,
                PRIMARY KEY (tenant, subject, session),
                FOREIGN KEY (tenant) REFERENCES tenants(id) ON DELETE CASCADE)"""
        )
    return db


def record_claim(principal: Principal, session: str, result: ChatResponse) -> None:
    if result.decisao is None:
        return
    snapshot = result.model_dump(
        mode="json", include={"decisao", "categoria_documento", "regras_aplicadas"},
    )
    snapshot["regras_aplicadas"] = [ref for ref in result.regras_aplicadas if is_evidence_reference(ref)]
    with closing(claim_connection(principal)) as db:
        ensure_tenant(db, principal.tenant)
        db.execute(
            """INSERT INTO workspace_claims VALUES (?,?,?,?,?)
               ON CONFLICT(tenant,subject,session) DO UPDATE SET
               updated_at=excluded.updated_at,snapshot=excluded.snapshot""",
            (principal.tenant, principal.subject, session, datetime.now(UTC).isoformat(),
             json.dumps(snapshot)),
        )
        db.commit()


@router.get("/me")
def me(response: Response, principal: Annotated[Principal, Depends(require(None))]):
    response.headers["Cache-Control"] = "no-store"
    return {"tenant": principal.tenant, "subject": principal.subject, "scopes": sorted(principal.scopes)}


@router.get("/claims")
def claims(response: Response, principal: Annotated[Principal, Depends(require("claims:read"))]):
    response.headers["Cache-Control"] = "no-store"
    with closing(claim_connection(principal)) as db:
        rows = db.execute(
            """SELECT session,updated_at,snapshot FROM workspace_claims WHERE tenant=? AND subject=?
               ORDER BY updated_at DESC LIMIT 100""", (principal.tenant, principal.subject),
        ).fetchall()
    return [{"session_id": row["session"], "updated_at": row["updated_at"],
             **json.loads(row["snapshot"])} for row in rows]
