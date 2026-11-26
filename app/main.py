"""HTTP API for the reimbursement agent.

uvicorn app.main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from fastapi import FastAPI, HTTPException
from langchain_core.messages import HumanMessage

from app.agents.supervisor.graph import (
    checkpointer,
    graph,
)
from app.llm import ModelUnavailable, load_environment
from app.schemas import (
    ChatRequest,
    ChatResponse,
    Decision,
)


load_environment()

app = FastAPI(
    title="Agente de Reembolso"
)


# Track sessions for the instance-wide reset endpoint.
_active_sessions: set[str] = set()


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


@app.post(
    "/chat",
    response_model=ChatResponse,
)
async def chat(
    req: ChatRequest,
) -> ChatResponse:

    _active_sessions.add(
        req.session_id
    )

    config = {
        "configurable": {
            "thread_id": req.session_id,
        }
    }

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

    try:
        estado_final = await graph.ainvoke(entrada, config=config)
    except ModelUnavailable:
        raise HTTPException(503, "O serviço de análise está temporariamente indisponível.") from None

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

    return ChatResponse(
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


@app.post("/reset")
async def reset() -> dict:
    # Remove os checkpoints de todas as
    # conversas usadas desde o último reset.
    for session_id in list(
        _active_sessions
    ):
        await checkpointer.adelete_thread(
            session_id
        )

    _active_sessions.clear()

    return {
        "status": "ok"
    }
