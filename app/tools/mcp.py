from __future__ import annotations

import json
import hashlib
import os
from typing import Any

import httpx

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from app.tools.agent_trust import require_protocol_identity
from app.security import access_store, insurer_principal

READ_TOOLS = {"consultar_beneficiario", "consultar_historico"}


class ProtocolApprovalRequired(PermissionError):
    def __init__(self, approval_id: str, digest: str):
        super().__init__("Human approval required.")
        self.approval_id = approval_id
        self.digest = digest


def _config() -> tuple[str, str]:
    url = os.getenv("MCP_OPERADORA_URL", "").strip()
    token = os.getenv("MCP_OPERADORA_TOKEN", "").strip()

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
    url, token = _config()

    headers = {
        "Authorization": f"Bearer {token}",
    }

    async with httpx.AsyncClient(headers=headers) as http_client:
        async with streamable_http_client(
            url,
            http_client=http_client,
        ) as (read_stream, write_stream, _):

            async with ClientSession(
                read_stream,
                write_stream,
            ) as session:

                await session.initialize()

                resultado = await session.call_tool(
                    nome,
                    argumentos,
                )

    if resultado.isError:
        raise RuntimeError(
            f"Insurer tool {nome} failed."
        )

    # Se o MCP retornar conteúdo estruturado, preferimos ele.
    structured = getattr(resultado, "structuredContent", None)
    if structured:
        return structured

    if not resultado.content:
        return {}

    item = resultado.content[0]
    texto = getattr(item, "text", None)

    if texto is None:
        raise RuntimeError(
            f"Unexpected response from insurer tool {nome}."
        )

    return json.loads(texto)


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
