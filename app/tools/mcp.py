from __future__ import annotations

import hashlib
import json
import os
from typing import Any

import anyio
import httpx
from mcp.client.streamable_http import streamable_http_client

from app.security import access_store, insurer_principal
from app.telemetry import span
from app.tools.agent_trust import require_protocol_identity
from mcp import ClientSession

READ_TOOLS = {"consultar_beneficiario", "consultar_historico"}


class InsurerUnavailable(RuntimeError):
    """The insurer did not return a trustworthy response."""


class ProtocolApprovalRequired(PermissionError):
    def __init__(self, approval_id: str, digest: str):
        super().__init__("Human approval required.")
        self.approval_id = approval_id
        self.digest = digest


def _timeout_seconds() -> float:
    try:
        value = float(os.getenv("TRUSTREFUND_MCP_TIMEOUT_SECONDS", "12"))
    except ValueError as error:
        raise RuntimeError("TRUSTREFUND_MCP_TIMEOUT_SECONDS must be numeric.") from error
    if not 1 <= value <= 120:
        raise RuntimeError("TRUSTREFUND_MCP_TIMEOUT_SECONDS must be between 1 and 120.")
    return value


def _config() -> tuple[str, str]:
    url = os.getenv("MCP_OPERADORA_URL", "").strip()
    from app.secrets import SecretUnavailable, configured_secret

    token: str | None
    try:
        token = configured_secret("MCP_OPERADORA_TOKEN").strip()
    except SecretUnavailable:
        token = None

    if not url:
        raise RuntimeError("MCP_OPERADORA_URL não configurada")

    if not token:
        raise RuntimeError("MCP_OPERADORA_TOKEN não configurado")

    return url, token


async def _call_tool(
    nome: str,
    argumentos: dict[str, Any],
    approval_id: str | None = None,
) -> dict[str, Any]:
    if nome in READ_TOOLS:
        insurer_principal("insurer:read", argumentos["carteirinha"])
    elif nome == "abrir_protocolo":
        principal = insurer_principal("protocol:request", argumentos["carteirinha"])
        await require_protocol_identity()
        digest = hashlib.sha256(json.dumps(argumentos, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if approval_id is None:
            raise ProtocolApprovalRequired(access_store().request_approval(principal, digest), digest)
        access_store().consume_approval(principal, approval_id, digest)
    else:
        raise PermissionError("Insurer tool is not allowlisted.")
    operation = {
        "consultar_beneficiario": "insurer_lookup",
        "consultar_historico": "insurer_history",
        "abrir_protocolo": "protocol_open",
    }[nome]
    with span("mcp", operation):
        try:
            with anyio.fail_after(_timeout_seconds()):
                return await _exchange(nome, argumentos)
        except Exception:  # noqa: BLE001 - remote MCP errors are normalized and redacted
            raise InsurerUnavailable("Insurer response unavailable.") from None


def _parse_response(result, tool: str, card: str) -> dict:
    if result.isError:
        raise ValueError("Insurer returned a tool error.")
    data = getattr(result, "structuredContent", None)
    if data is None and len(result.content) == 1:
        data = json.loads(getattr(result.content[0], "text", ""))
    if not isinstance(data, dict) or data.get("carteirinha") != card:
        raise ValueError("Insurer response does not match the requested record.")
    if tool == "consultar_historico" and (
        not isinstance(data.get("pedidos"), list) or not all(isinstance(row, dict) for row in data["pedidos"])
    ):
        raise ValueError("Invalid insurer history.")
    return data


async def _exchange(nome: str, argumentos: dict[str, Any]) -> dict:
    url, token = _config()

    headers = {
        "Authorization": f"Bearer {token}",
    }

    async with (
        httpx.AsyncClient(headers=headers, timeout=_timeout_seconds()) as http_client,
        streamable_http_client(
            url,
            http_client=http_client,
        ) as (read_stream, write_stream, _),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()
        resultado = await session.call_tool(nome, argumentos)

    return _parse_response(resultado, nome, argumentos["carteirinha"])


async def get_beneficiary(
    carteirinha: str,
) -> dict[str, Any]:
    return await _call_tool(
        "consultar_beneficiario",
        {
            "carteirinha": carteirinha,
        },
    )


async def get_claim_history(
    carteirinha: str,
) -> dict[str, Any]:
    return await _call_tool(
        "consultar_historico",
        {
            "carteirinha": carteirinha,
        },
    )


async def open_protocol(
    carteirinha: str,
    payload: dict[str, Any],
    approval_id: str | None = None,
) -> dict[str, Any]:
    return await _call_tool(
        "abrir_protocolo",
        {
            "carteirinha": carteirinha,
            "payload": payload,
        },
        approval_id=approval_id,
    )
