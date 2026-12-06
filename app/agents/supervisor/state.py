from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class ReimbursementState(TypedDict, total=False):
    session_id: str

    # add_messages acumula as mensagens entre os turnos
    messages: Annotated[list[BaseMessage], add_messages]

    mensagem_atual: str
    anexo_atual: dict[str, Any] | None

    carteirinha_sessao: str | None

    beneficiario: dict[str, Any] | None
    historico: dict[str, Any] | None

    documentos_recebidos: list[dict[str, Any]]

    categoria_documento: str | None
    dados_documento: dict[str, Any] | None

    regras_recuperadas: list[dict[str, Any]]
    regras_candidatas: list[str]
    regras_aplicadas: list[str]

    teto_urs: str | None
    valor_urs: str | None
    teto_brl: str | None

    decisao: str | None
    valor_solicitado_brl: str | None
    valor_reembolso_brl: str | None
    pendencias: list[str]

    protocolo: str | None

    proximo_agente: str | None

    ultimo_agente: str | None

    intencao: str | None
    pedido_terceiro: bool
    resposta_turno: str | None

    resposta_finalizada: bool

    precisa_historico: bool
    precisa_escalar: bool
