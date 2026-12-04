"""HTTP API for the reimbursement agent.

uvicorn app.main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from contextlib import AsyncExitStack, asynccontextmanager
from decimal import Decimal, InvalidOperation
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

import anyio
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, ConfigDict, StringConstraints

from app import audit, payments, workspace
from app.agents.supervisor.graph import (
    checkpointer,
    configure_checkpointer,
    graph,
)
from app.checkpoints import postgres_checkpointer, tenant_postgres_checkpointer
from app.database import (
    application_role_is_safe,
    check_database,
    close_pools,
    configured_database_url,
    current_schema_revision,
    expected_schema_revision,
    postgres_configured,
)
from app.llm import ModelUnavailable, load_environment
from app.observability import configure_azure_monitor
from app.request_limits import BodyLimit
from app.runtime_config import production_environment, validate_runtime_configuration
from app.schemas import (
    ChatRequest,
    ChatResponse,
    Decision,
)
from app.secrets import close_secret_resolver
from app.security import Principal, access_store, current_principal, require
from app.telemetry import RequestTelemetry
from app.tools.mcp import InsurerUnavailable, open_protocol

configure_azure_monitor()
load_environment()


@asynccontextmanager
async def lifespan(application: FastAPI):
    validate_runtime_configuration()
    database_url = configured_database_url()
    if database_url:
        revision = current_schema_revision()
        if revision != expected_schema_revision():
            raise RuntimeError("Database migrations are missing or out of date. Run Alembic before starting the API.")
    async with AsyncExitStack() as stack:
        persistent = await stack.enter_async_context(postgres_checkpointer())
        if persistent is not None:
            global graph, checkpointer
            graph, checkpointer = configure_checkpointer(persistent)
        application.state.persistence_ready = not database_url or check_database()
        application.state.checkpointer_ready = persistent is not None or not database_url
        try:
            yield
        finally:
            application.state.checkpointer_ready = False
            application.state.persistence_ready = False
            close_pools()
            close_secret_resolver()


app = FastAPI(
    title="Agente de Reembolso",
    lifespan=lifespan,
    docs_url=None if production_environment() else "/docs",
    redoc_url=None if production_environment() else "/redoc",
    openapi_url=None if production_environment() else "/openapi.json",
)
app.include_router(audit.router)
app.include_router(payments.router)
app.include_router(workspace.router)
app.add_middleware(BodyLimit, max_bytes=6 * 1024 * 1024)
origins = [value.strip() for value in os.getenv("TRUSTREFUND_CORS_ORIGINS", "").split(",") if value.strip()]
for origin in origins:
    parsed = urlsplit(origin)
    if (not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query
            or parsed.fragment or "*" in origin or any(char.isspace() for char in origin)
            or not (parsed.scheme == "https" or (
                parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            ))):
        raise RuntimeError("Configure explicit HTTPS or loopback CORS origins.")
app.add_middleware(
    CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type", "X-Audit-Operation-Id", "Idempotency-Key", "Payment-Signature"],
    expose_headers=["X-Audit-Event-Id", "X-Conversation-Closed", "X-Request-Id", "Payment-Required", "Payment-Response"],
)
app.add_middleware(RequestTelemetry)


class SecurityHeaders:
    def __init__(self, application):
        self.application = application

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.application(scope, receive, send)

        async def secured(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"),
                ])
                message = {**message, "headers": headers}
            await send(message)

        await self.application(scope, receive, secured)


app.add_middleware(SecurityHeaders)


def request_checkpoint_backend(scope: str):
    """Bind authentication and checkpoint operations to one request lifecycle."""
    async def resolve(principal: Principal = Depends(require(scope))):  # noqa: B008
        if postgres_configured():
            from app.agents.supervisor.graph import builder
            from app.telemetry import span

            with span("database", "langgraph_checkpoint"):
                async with tenant_postgres_checkpointer(principal.tenant) as saver:
                    yield principal, builder.compile(checkpointer=saver), saver
        else:
            yield principal, graph, checkpointer

    return resolve


chat_checkpoint_backend = request_checkpoint_backend("chat:run")
reset_checkpoint_backend = request_checkpoint_backend("sessions:reset")


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, _error: RequestValidationError):
    return JSONResponse({"detail": "Invalid request."}, status_code=422)


_CLOSE_MESSAGES = {
    "quero encerrar a conversa", "encerrar a conversa", "pode encerrar a conversa",
    "quero finalizar a conversa", "nao preciso de mais nada", "nao preciso de mais ajuda",
    "end this conversation", "i don't need anything else",
}


def _requests_closure(message: str) -> bool:
    normalized = unicodedata.normalize("NFKD", message.casefold())
    unaccented = "".join(char for char in normalized if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", unaccented.strip().rstrip(".!?").strip()) in _CLOSE_MESSAGES


def _optional_decimal(
    valor,
) -> Decimal | None:
    if valor is None:
        return None

    try:
        texto = str(valor).strip()

        texto = texto.replace(
            "R$",
            "",
        ).replace(
            " ",
            "",
        )

        if "," in texto and "." in texto:
            texto = texto.replace(
                ".",
                "",
            )
            texto = texto.replace(
                ",",
                ".",
            )

        elif "," in texto:
            texto = texto.replace(
                ",",
                ".",
            )

        return Decimal(texto)

    except (
        InvalidOperation,
        ValueError,
        TypeError,
    ):
        return None


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok"
    }


@app.get("/health/live")
def liveness() -> dict:
    return {"status": "ok"}


@app.get("/health/ready")
def readiness(request: Request) -> dict:
    if not request.app.state.persistence_ready or not request.app.state.checkpointer_ready:
        raise HTTPException(503, "Service dependencies are not ready.")
    if configured_database_url() and (
        not check_database() or current_schema_revision() != expected_schema_revision()
        or not application_role_is_safe()
    ):
        raise HTTPException(503, "Service dependencies are not ready.")
    return {"status": "ready"}


@app.post(
    "/chat",
    response_model=ChatResponse,
)
async def chat(
    req: ChatRequest,
    response: Response,
    backend: Annotated[tuple, Depends(chat_checkpoint_backend)],
    audit_operation: Annotated[UUID | None, Header(alias="X-Audit-Operation-Id")] = None,
) -> ChatResponse:

    principal, agent_graph, request_checkpointer = backend

    response.headers["Cache-Control"] = "no-store"
    thread_id = json.dumps([principal.tenant, principal.subject, req.session_id], separators=(",", ":"))
    if req.anexo is None and _requests_closure(req.mensagem):
        await request_checkpointer.adelete_thread(thread_id)
        access_store().remove_session(principal.tenant, thread_id)
        response.headers["X-Conversation-Closed"] = "true"
        return ChatResponse(resposta="Conversa encerrada. Se precisar de ajuda novamente, inicie uma nova sessão.")

    if audit_operation is not None:
        if "audit:create" not in principal.scopes:
            raise HTTPException(403, "Permission denied.")
        audit_store = await anyio.to_thread.run_sync(audit.store, response, principal)
        identity, rules_version = await audit.audit_context()

    access_store().register_session(principal, req.session_id, thread_id)

    config = {
        "configurable": {
            "thread_id": thread_id,
        }
    }

    if req.anexo is not None:
        prior = (await agent_graph.aget_state(config)).values
        previous = prior.get("anexo_atual") or {}
        if prior.get("decisao") in {Decision.APROVADO, Decision.APROVADO_PARCIAL, Decision.NEGADO} and (
            previous.get("base64") == req.anexo.base64
        ):
            return ChatResponse(
                resposta="Este comprovante já foi analisado nesta conversa. O reenvio não abre um novo pedido.",
            )

    # Estes campos pertencem SOMENTE ao turno atual.
    # Precisam ser sobrescritos para não reutilizarmos
    # o anexo ou a finalização do turno anterior.
    entrada = {
        "session_id": req.session_id,

        "messages": [
            HumanMessage(
                content=req.mensagem
            )
        ],

        "mensagem_atual": req.mensagem,

        "anexo_atual": (
            req.anexo.model_dump()
            if req.anexo
            else None
        ),

        "ultimo_agente": None,
        "proximo_agente": None,

        "resposta_turno": None,
        "resposta_finalizada": False,

        # É uma característica do turno,
        # não da conversa inteira.
        "pedido_terceiro": False,
    }

    context = current_principal.set(principal)
    try:
        estado_final = await agent_graph.ainvoke(entrada, config=config)
    except (ModelUnavailable, InsurerUnavailable):
        raise HTTPException(503, "O serviço de análise está temporariamente indisponível.") from None
    finally:
        current_principal.reset(context)

    resposta = (
        estado_final.get(
            "resposta_turno"
        )
        or
        "Não consegui concluir a análise deste turno."
    )

    decisao = estado_final.get(
        "decisao"
    )

    # Em um turno sobre terceiro, não devolvemos campos
    # persistidos do pedido do próprio beneficiário.
    # O estado da conversa continua preservado internamente;
    # apenas a resposta deste turno é sanitizada.
    if estado_final.get("pedido_terceiro") or decisao == Decision.FORA_DE_ESCOPO:
        return ChatResponse(
            resposta=resposta,
            categoria_documento=None,
            decisao=Decision.FORA_DE_ESCOPO,
            valor_solicitado_brl=None,
            valor_reembolso_brl=None,
            regras_aplicadas=[],
            protocolo=None,
            pendencias=[],
        )

    dados_documento = (
        estado_final.get(
            "dados_documento"
        )
        or {}
    )

    valor_solicitado = (
        estado_final.get(
            "valor_solicitado_brl"
        )
    )

    # Caso ainda não tenha sido copiado para o
    # campo final, usamos o valor documental.
    if valor_solicitado is None:
        valor_solicitado = (
            dados_documento.get(
                "valor_pago"
            )
        )

    result = ChatResponse(
        resposta=resposta,

        categoria_documento=(
            estado_final.get(
                "categoria_documento"
            )
        ),

        decisao=decisao,

        valor_solicitado_brl=(
            _optional_decimal(
                valor_solicitado
            )
        ),

        valor_reembolso_brl=(
            _optional_decimal(
                estado_final.get(
                    "valor_reembolso_brl"
                )
            )
        ),

        regras_aplicadas=(
            estado_final.get(
                "regras_aplicadas"
            )
            or []
        ),

        protocolo=(
            estado_final.get(
                "protocolo"
            )
        ),

        pendencias=(
            estado_final.get(
                "pendencias"
            )
            or []
        ),
    )
    if audit_operation is not None and result.decisao is not None:
        evidence = [
            ref for ref in result.regras_aplicadas
            if audit.is_evidence_reference(ref)
        ]
        record = await anyio.to_thread.run_sync(
            audit_store.create,
            audit.AuditRequest(operation_id=audit_operation, decision=result.decisao, evidence_refs=evidence),
            identity,
            rules_version,
        )
        response.headers["X-Audit-Event-Id"] = record.event["event_id"]
    if "claims:read" in principal.scopes and result.decisao is not None:
        await anyio.to_thread.run_sync(workspace.record_claim, principal, req.session_id, result)
    return result


@app.post("/reset")
async def reset(backend: Annotated[tuple, Depends(reset_checkpoint_backend)]) -> dict:
    principal, _, request_checkpointer = backend
    store = access_store()
    sessions = store.active_sessions(principal.tenant)
    for session_id in sessions:
        await request_checkpointer.adelete_thread(
            session_id
        )
        store.remove_session(principal.tenant, session_id)

    return {
        "status": "ok"
    }


class ApprovalConfirmation(BaseModel):
    payload_digest: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


@app.get("/security/approvals")
def list_approvals(response: Response, principal: Annotated[Principal, Depends(require("protocol:approve"))]):
    response.headers["Cache-Control"] = "no-store"
    return access_store().approvals(principal)


@app.put("/security/approvals/{approval_id}")
def approve_protocol(approval_id: UUID, confirmation: ApprovalConfirmation,
                     principal: Annotated[Principal, Depends(require("protocol:approve"))]):
    access_store().approve(principal, str(approval_id), confirmation.payload_digest)
    return {"status": "approved"}


@app.put("/security/approvals/{approval_id}/reject")
def reject_protocol(approval_id: UUID, confirmation: ApprovalConfirmation,
                    principal: Annotated[Principal, Depends(require("protocol:approve"))]):
    access_store().review(principal, str(approval_id), confirmation.payload_digest, "rejected")
    return {"status": "rejected"}


ShortText = Annotated[str, StringConstraints(max_length=256)]


class ProtocolFacts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    categoria: ShortText | None
    motivo: ShortText
    valor_solicitado_brl: ShortText | None
    codigo_procedimento: ShortText | None
    data_atendimento: ShortText | None


class ProtocolExecution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    carteirinha: ShortText
    payload: ProtocolFacts


@app.post("/security/protocols/{approval_id}/execute")
async def execute_protocol(approval_id: UUID, request: ProtocolExecution, response: Response,
                           principal: Annotated[Principal, Depends(require("protocol:request"))]):
    response.headers["Cache-Control"] = "no-store"
    context = current_principal.set(principal)
    try:
        result = await open_protocol(request.carteirinha, request.payload.model_dump(), str(approval_id))
    except HTTPException:
        raise
    except PermissionError:
        raise HTTPException(403, "Protocol execution denied.") from None
    except Exception:  # noqa: BLE001 - external protocol failures must not leak payloads
        raise HTTPException(503, "Protocol result unavailable. Reconcile before attempting again.") from None
    finally:
        current_principal.reset(context)
    protocol = result.get("protocolo")
    if not isinstance(protocol, str) or not protocol.isascii() or not protocol.isdigit() or len(protocol) > 32:
        raise HTTPException(503, "Protocol result unavailable. Reconcile before attempting again.")
    return {"protocolo": protocol}
