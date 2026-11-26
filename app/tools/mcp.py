from __future__ import annotations

import json
import os
from typing import Any

import httpx

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from app.tools.agent_trust import require_protocol_identity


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
) -> dict[str, Any]:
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
            f"Erro ao chamar MCP tool {nome}: {resultado.content}"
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
            f"Resposta inesperada do MCP em {nome}: {resultado.content}"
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
) -> dict[str, Any]:
    await require_protocol_identity()
    return await _call_tool(
        "abrir_protocolo",
        {
            "carteirinha": carteirinha,
            "payload": payload,
        },
    )
