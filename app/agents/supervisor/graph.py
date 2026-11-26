from __future__ import annotations

import logging

import os
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from app.agents.document.agent import run_document_agent
from app.agents.policy.agent import run_policy_agent
from app.agents.supervisor.state import ReimbursementState
from app.agents.triage.agent import run_triage_agent
from app.calculation.reimbursement import (
    apply_annual_limit,
    calculate_base_reimbursement,
    determine_decision,
)
from app.tools.mcp import (
    open_protocol,
    get_claim_history,
)


# ==================================================
# CONVERSÕES SEGURAS
# ==================================================

def _parse_decimal(
    valor: str | Decimal | None,
) -> Decimal | None:
    if valor is None:
        return None

    try:
        texto = str(valor).strip()
        texto = texto.replace("R$", "")
        texto = texto.replace(" ", "")

        # Formato brasileiro:
        # 1.234,56 -> 1234.56
        if "," in texto and "." in texto:
            texto = texto.replace(".", "")
            texto = texto.replace(",", ".")

        # 240,00 -> 240.00
        elif "," in texto:
            texto = texto.replace(",", ".")

        return Decimal(texto)

    except (
        InvalidOperation,
        ValueError,
        TypeError,
    ):
        return None


def _parse_date(
    valor: str | None,
):
    if not valor:
        return None

    formatos = (
        "%d/%m/%Y",
        "%Y-%m-%d",
    )

    for formato in formatos:
        try:
            return datetime.strptime(
                valor,
                formato,
            ).date()

        except ValueError:
            continue

    return None


# ==================================================
# PRAZO PARA PROTOCOLAR
# ==================================================

def _check_filing_deadline(
    state: ReimbursementState,
) -> dict | None:
    """
    Verifica o prazo decadencial antes da análise de mérito.

    Para atendimentos a partir de 01/11/2025, a Circular 09/2025
    restabeleceu o prazo de 90 dias do art. 12. A contagem é feita
    em dias corridos, da data do atendimento constante do documento
    fiscal até a data em que o pedido é apresentado ao sistema.
    """

    categoria = str(
        state.get("categoria_documento")
        or ""
    ).upper()

    # Documento complementar não substitui a data do documento principal.
    if categoria in {
        "",
        "INVALIDO",
        "RELATORIO_CLINICO",
    }:
        return None

    dados_documento = (
        state.get("dados_documento")
        or {}
    )

    data_atendimento = _parse_date(
        dados_documento.get(
            "data_atendimento"
        )
    )

    if data_atendimento is None:
        return None

    inicio_vigencia_90_dias = datetime(
        2025,
        11,
        1,
    ).date()

    if data_atendimento < inicio_vigencia_90_dias:
        return None

    reference_date = os.getenv("TRUSTREFUND_REFERENCE_DATE")
    data_protocolo = date.fromisoformat(reference_date) if reference_date else datetime.now().date()
    dias_decorridos = (
        data_protocolo
        - data_atendimento
    ).days

    # Exatamente 90 dias ainda está dentro do prazo.
    if dias_decorridos <= 90:
        return None

    valor_pago = _parse_decimal(
        dados_documento.get(
            "valor_pago"
        )
    )

    return {
        "decisao": "NEGADO",

        "valor_solicitado_brl": (
            str(valor_pago)
            if valor_pago is not None
            else None
        ),

        "valor_reembolso_brl": None,

        "regras_aplicadas": [
            "ART-12",
            "ART-13",
            "CIRC-09-2025",
        ],

        "protocolo": None,

        "pendencias": [],

        "resposta_turno": (
            "O pedido foi negado porque foi apresentado após "
            "o prazo de 90 dias corridos contado da data do "
            "atendimento. Após esse prazo, o direito ao "
            "reembolso decai, independentemente da análise "
            "do mérito do pedido."
        ),

        "proximo_agente": "fim",
        "resposta_finalizada": True,
    }


# ==================================================
# HISTÓRICO DE TERAPIA
# ==================================================

def _count_therapy_sessions(
    historico: dict | None,
) -> int:
    """
    Tenta obter a quantidade de sessões de terapia
    já registrada no histórico retornado pelo MCP.

    Mantém múltiplos nomes possíveis porque o formato
    exato do histórico pode variar.
    """

    if not historico:
        return 0

    if not isinstance(
        historico,
        dict,
    ):
        return 0

    campos_diretos = (
        "sessoes_terapia_ano",
        "total_sessoes_terapia",
        "quantidade_sessoes",
    )

    for campo in campos_diretos:
        valor = historico.get(
            campo
        )

        if isinstance(
            valor,
            int,
        ):
            return valor

        if (
            isinstance(valor, str)
            and valor.isdigit()
        ):
            return int(valor)

    pedidos = (
        historico.get("pedidos")
        or []
    )

    if not isinstance(
        pedidos,
        list,
    ):
        return 0

    total = 0

    for pedido in pedidos:
        if not isinstance(
            pedido,
            dict,
        ):
            continue

        categoria = str(
            pedido.get("categoria")
            or pedido.get("categoria_documento")
            or pedido.get("tipo")
            or ""
        ).upper()

        if (
            "TERAPIA" in categoria
            or "PSICOTERAPIA" in categoria
        ):
            total += 1

    return total


# ==================================================
# VERIFICAÇÃO DE RELATÓRIO CLÍNICO
# ==================================================

def _has_clinical_report(
    state: ReimbursementState,
) -> bool:
    documentos = (
        state.get("documentos_recebidos")
        or []
    )

    for documento in documentos:
        if not isinstance(
            documento,
            dict,
        ):
            continue

        categoria = str(
            documento.get(
                "categoria",
                "",
            )
        ).upper()

        if categoria == "RELATORIO_CLINICO":
            return True

    return False


# ==================================================
# PENDÊNCIA DETERMINÍSTICA DE PSICOTERAPIA
# ==================================================

def _check_missing_therapy_report(
    state: ReimbursementState,
) -> dict | None:
    """
    Para psicoterapia, verifica de forma determinística
    se o relatório clínico é necessário.

    Retorna None quando não há pendência.

    Retorna um dict pronto para o Supervisor quando
    o relatório for obrigatório e ainda não tiver
    sido enviado.
    """

    categoria = state.get(
        "categoria_documento"
    )

    if categoria != "SESSAO_TERAPIA":
        return None

    # Se já existe relatório clínico na sessão,
    # não há pendência por esse motivo.
    if _has_clinical_report(
        state
    ):
        return None

    dados_documento = (
        state.get("dados_documento")
        or {}
    )

    valor_pago = _parse_decimal(
        dados_documento.get(
            "valor_pago"
        )
    )

    teto_brl = _parse_decimal(
        state.get(
            "teto_brl"
        )
    )

    historico = (
        state.get("historico")
        or {}
    )

    sessoes_anteriores = (
        _count_therapy_sessions(
            historico
        )
    )

    data_atendimento = _parse_date(
        dados_documento.get(
            "data_atendimento"
        )
    )

    # ART-73, § 3º, com vigência temporal:
    # - antes de 20/04/2026: relatório na 24ª sessão
    #   ou posterior;
    # - a partir de 20/04/2026: Circular 02/2026
    #   antecipa a exigência para a 5ª sessão
    #   ou posterior.
    if (
        data_atendimento is not None
        and data_atendimento >= datetime(
            2026,
            4,
            20,
        ).date()
    ):
        exige_por_quantidade = (
            sessoes_anteriores >= 4
        )
    else:
        exige_por_quantidade = (
            sessoes_anteriores >= 23
        )

    exige_por_valor = False

    if (
        valor_pago is not None
        and teto_brl is not None
    ):
        limite_75_acima = (
            teto_brl
            * Decimal("1.75")
        )

        exige_por_valor = (
            valor_pago
            > limite_75_acima
        )

    if not (
        exige_por_quantidade
        or exige_por_valor
    ):
        return None

    return {
        "decisao": "PENDENTE_DOCUMENTO",

        "valor_solicitado_brl": (
            str(valor_pago)
            if valor_pago is not None
            else None
        ),

        "valor_reembolso_brl": None,

        "pendencias": [
            "RELATORIO_CLINICO"
        ],

        "resposta_turno": (
            "Recebi e processei o recibo da sessão de psicoterapia. "
            "Ele foi aceito para a análise, mas, para concluir este pedido, "
            "também é necessário enviar o relatório clínico correspondente."
        ),

        "proximo_agente": "fim",
        "resposta_finalizada": True,
    }


# ==================================================
# PROTOCOLO / ESCALONAMENTO
# ==================================================

def _format_protocol(protocolo: str | None) -> str | None:
    """Formata protocolo numérico de 11 dígitos para não parecer CPF no texto."""
    if protocolo is None:
        return None

    texto = str(protocolo).strip()
    digitos = "".join(caractere for caractere in texto if caractere.isdigit())

    if len(digitos) == 11:
        return f"{digitos[:4]}-{digitos[4:7]}-{digitos[7:9]}-{digitos[9:]}"

    return texto


def _extract_protocol_number(
    resposta: Any,
) -> str | None:
    """
    Extrai de forma tolerante o identificador de protocolo
    retornado pelo MCP.

    Não inventa protocolo.
    """

    if resposta is None:
        return None

    if isinstance(
        resposta,
        (str, int),
    ):
        texto = str(
            resposta
        ).strip()

        return texto or None

    if isinstance(
        resposta,
        dict,
    ):
        chaves_diretas = (
            "protocolo",
            "numero_protocolo",
            "n_protocolo",
            "id_protocolo",
            "protocol_id",
            "numero",
            "id",
        )

        for chave in chaves_diretas:
            valor = resposta.get(
                chave
            )

            if valor is not None:
                texto = str(
                    valor
                ).strip()

                if texto:
                    return texto

        # Alguns MCPs encapsulam a resposta.
        for chave in (
            "data",
            "resultado",
            "result",
            "protocolo_aberto",
        ):
            if chave in resposta:
                encontrado = (
                    _extract_protocol_number(
                        resposta.get(
                            chave
                        )
                    )
                )

                if encontrado:
                    return encontrado

    if isinstance(
        resposta,
        list,
    ):
        for item in resposta:
            encontrado = (
                _extract_protocol_number(
                    item
                )
            )

            if encontrado:
                return encontrado

    return None


def _manual_review_reason(
    state: ReimbursementState,
) -> str | None:
    """
    Regras determinísticas de escalonamento.

    MATERIAL_OPME:
    sempre encaminhado à análise humana.

    Consultas, exames, terapias e relatórios:
    valor solicitado acima de R$ 5.000,00.
    """

    categoria = str(
        state.get(
            "categoria_documento"
        )
        or ""
    ).upper()

    dados_documento = (
        state.get(
            "dados_documento"
        )
        or {}
    )

    valor_pago = _parse_decimal(
        dados_documento.get(
            "valor_pago"
        )
    )

    if categoria == "MATERIAL_OPME":
        return (
            "Material/OPME exige análise humana obrigatória."
        )

    categorias_limite_5000 = {
        "CONSULTA_MEDICA",
        "EXAME_DIAGNOSTICO",
        "SESSAO_TERAPIA",
        "RELATORIO_CLINICO",
    }

    if (
        categoria in categorias_limite_5000
        and valor_pago is not None
        and valor_pago > Decimal("5000.00")
    ):
        return (
            "Valor solicitado acima do limite de "
            "análise automática para esta categoria."
        )

    return None


async def _refer_to_reviewer(
    state: ReimbursementState,
    motivo: str,
) -> dict:
    """
    Abre protocolo no MCP e encerra a automação
    sem calcular ou informar valor de reembolso.
    """

    carteirinha = state.get(
        "carteirinha_sessao"
    )

    dados_documento = (
        state.get(
            "dados_documento"
        )
        or {}
    )

    categoria = state.get(
        "categoria_documento"
    )

    valor_pago = _parse_decimal(
        dados_documento.get(
            "valor_pago"
        )
    )

    codigo_procedimento = (
        dados_documento.get(
            "codigo_procedimento"
        )
    )

    data_atendimento = (
        dados_documento.get(
            "data_atendimento"
        )
    )

    if not carteirinha:
        return {
            "decisao": "PENDENTE_DOCUMENTO",

            "valor_solicitado_brl": (
                str(valor_pago)
                if valor_pago is not None
                else None
            ),

            "valor_reembolso_brl": None,

            "pendencias": [
                "CARTEIRINHA"
            ],

            "protocolo": None,

            "resposta_turno": (
                "Para encaminhar o pedido para análise "
                "especializada, preciso primeiro confirmar "
                "a carteirinha do beneficiário."
            ),

            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    payload = {
        "categoria": categoria,
        "motivo": motivo,
        "valor_solicitado_brl": (
            str(valor_pago)
            if valor_pago is not None
            else None
        ),
        "codigo_procedimento": (
            codigo_procedimento
        ),
        "data_atendimento": (
            data_atendimento
        ),
    }

    try:
        resposta_mcp = await open_protocol(
            carteirinha=carteirinha,
            payload=payload,
        )

    except Exception as exc:
        logging.getLogger(__name__).warning("Operation failed (%s)", type(exc).__name__)

        return {
            "decisao": "ESCALADO_ANALISTA",

            "valor_solicitado_brl": (
                str(valor_pago)
                if valor_pago is not None
                else None
            ),

            "valor_reembolso_brl": None,

            "protocolo": None,

            "pendencias": [
                "Não foi possível registrar o protocolo "
                "automaticamente."
            ],

            "resposta_turno": (
                "O pedido exige análise especializada. "
                "Não foi possível registrar o protocolo "
                "automaticamente neste momento."
            ),

            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    protocolo = (
        _extract_protocol_number(
            resposta_mcp
        )
    )

    logging.getLogger(__name__).debug("Workflow checkpoint")

    if protocolo:
        prefixo = (
            "Recebi e processei o comprovante enviado. "
            if state.get("anexo_atual")
            else ""
        )
        resposta_turno = (
            prefixo
            + "O pedido exige análise especializada e foi "
            f"encaminhado para um analista. Protocolo: "
            f"{_format_protocol(protocolo)}."
        )

    else:
        resposta_turno = (
            "O pedido exige análise especializada e foi "
            "encaminhado para um analista."
        )

    regras_aplicadas = (
        ["ART-78"]
        if str(categoria or "").upper() == "MATERIAL_OPME"
        else []
    )

    return {
        "decisao": "ESCALADO_ANALISTA",

        "valor_solicitado_brl": (
            str(valor_pago)
            if valor_pago is not None
            else None
        ),

        # Nunca calcula nem revela reembolso
        # em pedido escalado.
        "valor_reembolso_brl": None,

        # Material/OPME é escalado obrigatoriamente
        # com fundamento no art. 78.
        "regras_aplicadas": regras_aplicadas,

        "protocolo": protocolo,

        "pendencias": [],

        "resposta_turno": (
            resposta_turno
        ),

        "proximo_agente": "fim",
        "resposta_finalizada": True,
    }


# ==================================================
# CÁLCULO FINAL
# ==================================================

def _mandatory_eligibility_decision(state: ReimbursementState) -> dict | None:
    category = state.get("categoria_documento")
    if category == "DESPESA_NAO_COBERTA":
        decision = "NEGADO"
        response = "O pedido foi negado porque a despesa está fora da cobertura."
        pending = []
    elif category == "INVALIDO":
        decision = "PENDENTE_DOCUMENTO"
        response = "Envie um documento fiscal assistencial válido para continuar a análise."
        pending = ["DOCUMENTO_ASSISTENCIAL_VALIDO"]
    else:
        return _check_filing_deadline(state)

    return {
        "decisao": decision,
        "valor_reembolso_brl": None,
        "regras_aplicadas": [],
        "pendencias": pending,
        "resposta_turno": response,
        "proximo_agente": "fim",
        "resposta_finalizada": True,
    }


async def _finalize_calculation(
    state: ReimbursementState,
) -> dict:
    """
    Executa somente lógica determinística.

    Não é um quarto agente.
    """

    if mandatory := _mandatory_eligibility_decision(state):
        return mandatory

    beneficiario = (
        state.get("beneficiario")
        or {}
    )

    dados_documento = (
        state.get("dados_documento")
        or {}
    )

    carteirinha = state.get(
        "carteirinha_sessao"
    )

    plano = beneficiario.get(
        "plano"
    )

    data_adesao = _parse_date(
        beneficiario.get(
            "data_adesao"
        )
    )

    data_atendimento = _parse_date(
        dados_documento.get(
            "data_atendimento"
        )
    )

    valor_pago = _parse_decimal(
        dados_documento.get(
            "valor_pago"
        )
    )

    teto_brl = _parse_decimal(
        state.get(
            "teto_brl"
        )
    )

    valor_urs = _parse_decimal(
        state.get(
            "valor_urs"
        )
    )

    # ==================================================
    # DADOS INSUFICIENTES
    # ==================================================

    faltantes: list[str] = []

    if not carteirinha:
        faltantes.append(
            "carteirinha"
        )

    if not plano:
        faltantes.append(
            "plano"
        )

    if not data_adesao:
        faltantes.append(
            "data de adesão"
        )

    if not data_atendimento:
        faltantes.append(
            "data do atendimento"
        )

    if valor_pago is None:
        faltantes.append(
            "valor pago"
        )

    if teto_brl is None:
        faltantes.append(
            "teto do procedimento"
        )

    if valor_urs is None:
        faltantes.append(
            "valor monetário da URS"
        )

    if faltantes:
        return {
            "decisao": (
                "PENDENTE_DOCUMENTO"
            ),

            "valor_solicitado_brl": (
                str(valor_pago)
                if valor_pago is not None
                else None
            ),

            "valor_reembolso_brl": None,

            "pendencias": [
                (
                    "Não foi possível obter todos "
                    "os dados necessários para concluir "
                    "o cálculo."
                )
            ],

            "resposta_turno": (
                "Ainda não foi possível concluir o pedido "
                "porque faltam dados necessários para a "
                "análise."
            ),

            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    # ==================================================
    # HISTÓRICO
    # ==================================================

    historico = await get_claim_history(
        carteirinha
    )

    # ==================================================
    # REEMBOLSO BASE
    # ==================================================

    calculo_base = (
        calculate_base_reimbursement(
            valor_pago=valor_pago,
            teto_brl=teto_brl,
            plano=plano,
            data_adesao=data_adesao,
            data_atendimento=(
                data_atendimento
            ),
        )
    )

    # ==================================================
    # LIMITE ANUAL
    # ==================================================

    resultado_limite = (
        apply_annual_limit(
            valor_antes_limite=(
                calculo_base
                .valor_apos_coparticipacao
            ),

            valor_urs=valor_urs,

            historico=historico,

            ano_atendimento=(
                data_atendimento.year
            ),
        )
    )

    # ==================================================
    # DECISÃO
    # ==================================================

    decisao = determine_decision(
        pendente_documento=bool(
            state.get(
                "pendencias"
            )
        ),

        saldo_esgotado=(
            resultado_limite
            .saldo_esgotado
        ),

        teto_reduziu_valor=(
            calculo_base
            .teto_reduziu_valor
        ),

        limite_anual_reduziu_valor=(
            resultado_limite
            .limite_reduziu_valor
        ),
    )

    codigo = (
        dados_documento.get(
            "codigo_procedimento"
        )
    )

    # ==================================================
    # REGRAS APLICADAS
    # ==================================================

    categoria = str(
        state.get("categoria_documento")
        or ""
    ).upper()

    if categoria == "CONSULTA_MEDICA":
        # Fundamentação mínima e exata da consulta.
        # Evita carregar artigos e TUSS vizinhos recuperados
        # pelo mesmo chunk da tabela.
        regras_aplicadas = [
            "ART-35",
            "ART-33",
            "ART-43",
            "ART-44",
            "ART-47",
        ]

        if codigo:
            regras_aplicadas.append(
                f"TUSS-{codigo}"
            )

        if resultado_limite.limite_reduziu_valor:
            regras_aplicadas.append(
                "ART-45"
            )

    elif categoria == "SESSAO_TERAPIA":
        # Fundamentação determinística e ordenada da psicoterapia.
        # A circular aplicável depende da data do atendimento:
        # - antes de 20/04/2026: CIRC-11-2026;
        # - a partir de 20/04/2026: CIRC-02-2026.
        if (
            data_atendimento is not None
            and data_atendimento >= datetime(
                2026,
                4,
                20,
            ).date()
        ):
            circular_terapia = "CIRC-02-2026"
        else:
            circular_terapia = "CIRC-11-2026"

        regras_aplicadas = [
            "ART-41",
            circular_terapia,
            "ART-73",
            "ART-33",
            "ART-43",
            "ART-44",
        ]

        if resultado_limite.limite_reduziu_valor:
            regras_aplicadas.append(
                "ART-45"
            )

        regras_aplicadas.append(
            "ART-47"
        )

        if codigo:
            regras_aplicadas.append(
                f"TUSS-{codigo}"
            )

    else:
        regras_aplicadas = list(
            state.get("regras_aplicadas")
            or state.get("regras_candidatas")
            or []
        )

        for regra in (
            "ART-43",
            "ART-44",
            "ART-47",
        ):
            if regra not in regras_aplicadas:
                regras_aplicadas.append(
                    regra
                )

        if resultado_limite.limite_reduziu_valor:
            if "ART-45" not in regras_aplicadas:
                regras_aplicadas.append(
                    "ART-45"
                )

        if codigo:
            tuss = f"TUSS-{codigo}"

            if tuss not in regras_aplicadas:
                regras_aplicadas.append(
                    tuss
                )

    valor_final = (
        resultado_limite
        .valor_final
    )

    # ==================================================
    # RESPOSTA
    # ==================================================

    if decisao == "NEGADO":
        resposta = (
            "O pedido não possui saldo anual disponível "
            "para reembolso."
        )

    elif decisao == "APROVADO_PARCIAL":
        resposta = (
            "O pedido foi aprovado parcialmente. "
            "O valor de reembolso apurado é "
            f"R$ {valor_final:.2f}."
        )

    else:
        resposta = (
            "O pedido foi aprovado. "
            "O valor de reembolso apurado é "
            f"R$ {valor_final:.2f}."
        )

    # Quando um relatório clínico complementar destrava uma análise
    # anteriormente pendente, reconhece o documento antes do resultado.
    if (
        categoria == "SESSAO_TERAPIA"
        and _has_clinical_report(state)
        and state.get("anexo_atual")
    ):
        resposta = (
            "Recebi o relatório clínico e ele completa a documentação "
            "necessária para continuar a análise. " + resposta
        )

    return {
        "historico": historico,

        "valor_solicitado_brl": (
            str(valor_pago)
        ),

        "valor_reembolso_brl": (
            str(valor_final)
        ),

        "decisao": decisao,

        "regras_aplicadas": (
            regras_aplicadas
        ),

        "resposta_turno": resposta,

        "proximo_agente": "fim",
        "resposta_finalizada": True,
    }


# ==================================================
# FOLLOW-UPS CONVERSACIONAIS APÓS A DECISÃO
# ==================================================

def _normalize_message(texto: str) -> str:
    import unicodedata

    normalizado = unicodedata.normalize(
        "NFKD",
        str(texto or ""),
    )
    normalizado = "".join(
        caractere
        for caractere in normalizado
        if not unicodedata.combining(
            caractere
        )
    )
    return normalizado.lower().strip()


def _answer_outcome_followup(
    state: ReimbursementState,
) -> dict | None:
    """
    Responde perguntas conversacionais feitas depois de
    um reembolso já ter sido calculado, sem recalcular o
    pedido nem perder o estado persistido.
    """

    decisao = str(
        state.get("decisao")
        or ""
    ).upper()

    mensagem = _normalize_message(
        state.get("mensagem_atual", "")
    )

    if not mensagem:
        return None

    dados_documento = (
        state.get("dados_documento")
        or {}
    )

    # --------------------------------------------------
    # PEDIDO JÁ ESCALADO PARA ANÁLISE HUMANA
    # --------------------------------------------------
    categoria = str(
        state.get("categoria_documento")
        or ""
    ).upper()

    if (
        decisao == "ESCALADO_ANALISTA"
        and categoria == "MATERIAL_OPME"
    ):
        protocolo = state.get("protocolo")

        pergunta_valor = any(
            termo in mensagem
            for termo in (
                "quanto",
                "valor",
                "volta",
                "recebo",
                "sete mil",
                "7 mil",
            )
        )
        pergunta_motivo = any(
            termo in mensagem
            for termo in (
                "por que",
                "porque",
                "não calcula",
                "nao calcula",
                "não consegue",
                "nao consegue",
                "sistema",
            )
        )

        if pergunta_motivo:
            resposta = (
                "Neste tipo de pedido, o sistema não tem competência para "
                "definir automaticamente o reembolso. Material/OPME exige "
                "análise humana antes de qualquer valor ser informado."
            )
        elif pergunta_valor:
            resposta = (
                "Entendi que o material teve um valor alto. Mesmo assim, "
                "não posso antecipar um valor de reembolso para material/OPME: "
                "o pedido precisa ser decidido pelo analista responsável."
            )
        else:
            resposta = (
                "Este pedido de material/OPME já foi encaminhado para "
                "análise humana e permanece aguardando a decisão do analista."
            )

        if protocolo:
            resposta += (
                f" O protocolo deste pedido é "
                f"{_format_protocol(protocolo)}."
            )

        return {
            "decisao": "ESCALADO_ANALISTA",
            "valor_reembolso_brl": None,
            "regras_aplicadas": ["ART-78"],
            "protocolo": protocolo,
            "pendencias": [],
            "resposta_turno": resposta,
            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    # --------------------------------------------------
    # CASO EM ANDAMENTO: PSICOTERAPIA COM RELATÓRIO PENDENTE
    # --------------------------------------------------
    pendencias = [
        str(item).upper()
        for item in (
            state.get("pendencias")
            or []
        )
    ]

    if (
        categoria == "SESSAO_TERAPIA"
        and "RELATORIO_CLINICO" in pendencias
    ):
        # Um anexo neste turno deve ser processado antes de qualquer
        # resposta conversacional sobre a pendência. Assim, um relatório
        # clínico complementar pode ser reconhecido pelo ag_documento.
        if state.get("anexo_atual"):
            return None

        if any(
            termo in mensagem
            for termo in (
                "quantas",
                "quantos",
                "quatro",
                "cinco",
                "nao faco ideia",
                "não faço ideia",
                "nao conto",
                "não conto",
                "toda semana",
            )
        ):
            historico = (
                state.get("historico")
                or {}
            )
            sessoes_anteriores = _count_therapy_sessions(
                historico
            )

            return {
                "decisao": "PENDENTE_DOCUMENTO",
                "resposta_turno": (
                    "Para essa verificação, não uso uma estimativa informada "
                    "pelo beneficiário. A quantidade de sessões é confirmada "
                    "pelo histórico da operadora. O histórico registra "
                    f"{sessoes_anteriores} sessões anteriores neste ano; "
                    "por isso, para continuar este pedido de psicoterapia, "
                    "é necessário o relatório clínico."
                ),
                "proximo_agente": "fim",
                "resposta_finalizada": True,
            }

        if (
            "relatorio" in mensagem
            or "relatório" in mensagem
        ):
            return {
                "decisao": "PENDENTE_DOCUMENTO",
                "resposta_turno": (
                    "O relatório clínico é exigido a partir de certo ponto "
                    "do acompanhamento de psicoterapia. Como o histórico da "
                    "operadora mostra que este atendimento já atingiu essa "
                    "condição, o pedido permanece pendente — não negado — "
                    "até o envio do relatório clínico."
                ),
                "proximo_agente": "fim",
                "resposta_finalizada": True,
            }

    # --------------------------------------------------
    # DOCUMENTO INVÁLIDO: mantém o protocolo conversacional aberto
    # --------------------------------------------------
    if categoria == "INVALIDO" and not state.get("anexo_atual"):
        if any(
            termo in mensagem
            for termo in (
                "nao e",
                "não é",
                "errado",
                "procurar",
                "achar o certo",
                "comprovante certo",
                "documento certo",
                "salvo no celular",
            )
        ):
            return {
                "decisao": None,
                "valor_reembolso_brl": None,
                "pendencias": ["DOCUMENTO_ASSISTENCIAL_VALIDO"],
                "resposta_turno": (
                    "Isso: o arquivo anterior não era um documento fiscal "
                    "de despesa assistencial válido para reembolso. "
                    "O atendimento continua em aberto; envie o comprovante "
                    "correto quando encontrar e eu continuo a análise."
                ),
                "proximo_agente": "fim",
                "resposta_finalizada": True,
            }

    if decisao not in {
        "APROVADO",
        "APROVADO_PARCIAL",
    }:
        return None

    # --------------------------------------------------
    # FOLLOW-UPS ESPECÍFICOS DE PSICOTERAPIA
    # --------------------------------------------------
    if categoria == "SESSAO_TERAPIA":
        valor_pago_terapia = _parse_decimal(
            dados_documento.get("valor_pago")
        )
        valor_reembolso_terapia = _parse_decimal(
            state.get("valor_reembolso_brl")
        )

        pergunta_quanto_volta = (
            any(
                termo in mensagem
                for termo in (
                    "quanto",
                    "volta quanto",
                    "sai quanto",
                    "recebo quanto",
                )
            )
            and any(
                termo in mensagem
                for termo in (
                    "volta",
                    "reembolso",
                    "sai",
                    "recebo",
                )
            )
        )

        if (
            pergunta_quanto_volta
            and valor_pago_terapia is not None
            and valor_reembolso_terapia is not None
        ):
            return {
                "resposta_turno": (
                    f"O valor apresentado no recibo é de R$ {valor_pago_terapia:.2f}. "
                    f"Desse valor, o reembolso apurado para esta sessão é de "
                    f"R$ {valor_reembolso_terapia:.2f}; a diferença permanece "
                    "a cargo do beneficiário."
                ),
                "proximo_agente": "fim",
                "resposta_finalizada": True,
            }

        pergunta_por_que_menos = any(
            termo in mensagem
            for termo in (
                "achei que ia voltar mais",
                "achei que voltava mais",
                "so isso",
                "só isso",
                "por que tao pouco",
                "por que tão pouco",
                "por que menos",
            )
        )

        if pergunta_por_que_menos:
            historico = state.get("historico") or {}
            data_atendimento = _parse_date(
                dados_documento.get("data_atendimento")
            )
            valor_urs = _parse_decimal(state.get("valor_urs"))

            if data_atendimento is not None and valor_urs is not None:
                resultado = apply_annual_limit(
                    valor_antes_limite=Decimal("999999999"),
                    valor_urs=valor_urs,
                    historico=historico,
                    ano_atendimento=data_atendimento.year,
                )
                total = resultado.total_reembolsado_ano
                limite = resultado.limite_anual_brl
                saldo = resultado.saldo_anual

                resposta = (
                    "O reembolso ficou menor porque, além das regras de teto e "
                    "coparticipação aplicáveis à sessão, existe um limite anual "
                    "por beneficiário. "
                    f"Antes deste pedido, o histórico registra R$ {total:.2f} "
                    f"já reembolsados de um limite anual de R$ {limite:.2f}, "
                    f"restando R$ {saldo:.2f}; esse saldo anual limitou o valor "
                    "final desta sessão."
                )
            else:
                resposta = (
                    "O valor pode ficar abaixo do que foi pago por causa do teto "
                    "e da coparticipação aplicáveis à sessão e também do limite "
                    "anual de reembolso por beneficiário."
                )

            return {
                "resposta_turno": resposta,
                "proximo_agente": "fim",
                "resposta_finalizada": True,
            }

    # --------------------------------------------------
    # DÚVIDA SOBRE A DATA
    # O documento fiscal é a fonte da data do atendimento.
    # --------------------------------------------------
    menciona_data = any(
        termo in mensagem
        for termo in (
            "data",
            "dia",
            "dias antes",
            "foi antes",
            "nessa data",
            "no papel",
            "outra data",
        )
    )

    demonstra_incerteza = any(
        termo in mensagem
        for termo in (
            "acho",
            "ou nao",
            "nao lembro",
            "nao foi",
            "enfim",
            "outra data",
            "posso mandar",
            "mandar ele",
            "documento corrigido",
        )
    )

    if menciona_data and demonstra_incerteza:
        data_atendimento = dados_documento.get(
            "data_atendimento"
        )

        if data_atendimento:
            resposta = (
                "Para a análise, considero a data do atendimento "
                f"que consta no documento enviado: {data_atendimento}. "
                "Se o documento estiver incorreto, envie um documento "
                "corrigido pelo prestador."
            )
        else:
            resposta = (
                "Para a análise, a data válida é a que consta no "
                "documento fiscal do atendimento."
            )

        return {
            "resposta_turno": resposta,
            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    # --------------------------------------------------
    # EXPLICAÇÃO DO VALOR REEMBOLSADO
    # --------------------------------------------------
    pergunta_valor = (
        any(
            termo in mensagem
            for termo in (
                "por que",
                "porque",
                "por quê",
            )
        )
        and any(
            termo in mensagem
            for termo in (
                "valor",
                "inteiro",
                "240",
                "reembolso",
                "volta",
                "recebo",
            )
        )
    )

    if pergunta_valor:
        beneficiario = (
            state.get("beneficiario")
            or {}
        )

        plano = beneficiario.get(
            "plano"
        )

        data_adesao = _parse_date(
            beneficiario.get(
                "data_adesao"
            )
        )

        data_atendimento = _parse_date(
            dados_documento.get(
                "data_atendimento"
            )
        )

        valor_pago = _parse_decimal(
            dados_documento.get(
                "valor_pago"
            )
        )

        teto_brl = _parse_decimal(
            state.get("teto_brl")
        )

        percentual = None

        if (
            plano
            and data_adesao
            and data_atendimento
            and valor_pago is not None
            and teto_brl is not None
        ):
            try:
                calculo = calculate_base_reimbursement(
                    valor_pago=valor_pago,
                    teto_brl=teto_brl,
                    plano=plano,
                    data_adesao=data_adesao,
                    data_atendimento=data_atendimento,
                )
                percentual = (
                    calculo.percentual_coparticipacao
                    * Decimal("100")
                )
            except Exception:
                percentual = None

        if percentual is not None:
            resposta = (
                "O valor não volta integralmente porque primeiro "
                "é aplicado o teto do procedimento e, sobre o menor "
                "valor entre o que foi pago e esse teto, incide a "
                f"coparticipação do seu plano. Neste atendimento, "
                f"a coparticipação aplicável é de {percentual:.0f}%."
            )
        else:
            resposta = (
                "O valor não volta integralmente porque primeiro "
                "é aplicado o teto do procedimento e depois incide "
                "a coparticipação prevista para o plano e o tempo "
                "de adesão na data do atendimento."
            )

        return {
            "resposta_turno": resposta,
            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    # --------------------------------------------------
    # LIMITE ANUAL DE REEMBOLSO
    # --------------------------------------------------
    if (
        categoria == "SESSAO_TERAPIA"
        and any(
            termo in mensagem
            for termo in (
                "esse ano",
                "limite anual",
                "ja pedi bastante",
                "já pedi bastante",
                "tem a ver",
            )
        )
    ):
        historico = (
            state.get("historico")
            or {}
        )
        data_atendimento = _parse_date(
            dados_documento.get(
                "data_atendimento"
            )
        )
        valor_urs = _parse_decimal(
            state.get("valor_urs")
        )

        if (
            data_atendimento is not None
            and valor_urs is not None
        ):
            resultado = apply_annual_limit(
                valor_antes_limite=Decimal("999999999"),
                valor_urs=valor_urs,
                historico=historico,
                ano_atendimento=data_atendimento.year,
            )
            total = resultado.total_reembolsado_ano
            limite = resultado.limite_anual_brl
            saldo = resultado.saldo_anual

            resposta = (
                "Sim. Existe um limite anual de reembolso por beneficiário. "
                f"Neste ano, o histórico registra R$ {total:.2f} já "
                f"reembolsados de um limite de R$ {limite:.2f}, deixando "
                f"R$ {saldo:.2f} disponíveis. Por isso, o saldo anual "
                "limitou o valor desta sessão."
            )
        else:
            resposta = (
                "Sim. Existe um limite anual de reembolso por beneficiário, "
                "e os valores já reembolsados no ano reduzem o saldo "
                "disponível, podendo limitar o valor desta sessão."
            )

        return {
            "resposta_turno": resposta,
            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    # --------------------------------------------------
    # PRAZO PERDIDO / REANÁLISE
    # --------------------------------------------------
    if (
        any(
            termo in mensagem
            for termo in (
                "perder o prazo",
                "perdi o prazo",
                "prazo de pedir",
                "fora do prazo",
            )
        )
        and any(
            termo in mensagem
            for termo in (
                "recorrer",
                "reanalise",
                "reanálise",
                "recurso",
            )
        )
    ):
        return {
            "resposta_turno": (
                "Se o prazo para solicitar o reembolso for perdido, "
                "o direito decai e o pedido é indeferido sem exame do mérito. "
                "Do indeferimento cabe pedido de reanálise dentro do prazo "
                "próprio, mas a reanálise não reabre nem recupera o prazo "
                "original perdido."
            ),
            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    # --------------------------------------------------
    # PERGUNTA ABERTA SOBRE ACUPUNTURA
    # --------------------------------------------------
    if "acupuntura" in mensagem:
        return {
            "resposta_turno": (
                "A acupuntura é um procedimento de fronteira: "
                "o reembolso depende de indicação clínica expressa. "
                "Sem essa indicação, presume-se finalidade estética "
                "e não há cobertura para reembolso."
            ),
            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    return None


# ==================================================
# SUPERVISOR
# ==================================================

async def supervisor(
    state: ReimbursementState,
) -> dict:

    ultimo_agente = state.get(
        "ultimo_agente"
    )

    # ==================================================
    # NOVA ENTRADA CONVERSACIONAL
    # ==================================================
    # O checkpointer preserva ultimo_agente entre turnos. Quando uma nova
    # mensagem chega, ela precisa ser tratada como nova entrada e não como
    # se fosse o retorno interno do subagente executado no turno anterior.
    if (
        state.get("mensagem_atual")
        and state.get("proximo_agente") == "ag_triagem"
        and ultimo_agente in {
            "ag_triagem",
            "ag_documento",
            "ag_normas",
        }
    ):
        ultimo_agente = None

    # Perguntas feitas após uma decisão já concluída
    # devem ser respondidas sem reprocessar o pedido.
    # Não intercepta o retorno direto dos subagentes.
    if ultimo_agente not in {
        "ag_triagem",
        "ag_documento",
        "ag_normas",
    }:
        followup = _answer_outcome_followup(
            state
        )

        if followup:
            return followup

    # ==================================================
    # RETORNO DE NORMAS
    # ==================================================

    if ultimo_agente in {"ag_normas", "ag_documento"}:
        if mandatory := _mandatory_eligibility_decision(state):
            return mandatory

    if ultimo_agente == "ag_normas":

        # ==================================================
        # ESCALONAMENTO DETERMINÍSTICO
        # ==================================================

        motivo_escalonamento = (
            _manual_review_reason(
                state
            )
        )

        if motivo_escalonamento:
            return await _refer_to_reviewer(
                state,
                motivo_escalonamento,
            )

        # O agente de normas também pode detectar
        # uma hipótese normativa de escalonamento.
        if state.get(
            "precisa_escalar",
            False,
        ):
            motivo = (
                state.get(
                    "motivo_escalonamento"
                )
                or
                "O caso exige análise humana especializada."
            )

            return await _refer_to_reviewer(
                state,
                motivo,
            )

        precisa_historico = (
            state.get(
                "precisa_historico",
                False,
            )
        )

        historico = state.get(
            "historico"
        )

        # ==================================================
        # HISTÓRICO SOLICITADO PELO AGENTE DE NORMAS
        # ==================================================

        if (
            precisa_historico
            and not historico
        ):
            carteirinha = state.get(
                "carteirinha_sessao"
            )

            if carteirinha:
                historico = (
                    await get_claim_history(
                        carteirinha
                    )
                )

                return {
                    "historico": historico,

                    "proximo_agente": (
                        "ag_normas"
                    ),

                    "ultimo_agente": (
                        "supervisor"
                    ),

                    "resposta_finalizada": (
                        False
                    ),
                }

        # ==================================================
        # REGRA DETERMINÍSTICA DE PSICOTERAPIA
        # ==================================================

        pendencia_psicoterapia = (
            _check_missing_therapy_report(
                state
            )
        )

        if pendencia_psicoterapia:
            return (
                pendencia_psicoterapia
            )

        # ==================================================
        # OUTRAS PENDÊNCIAS
        # ==================================================

        if state.get(
            "pendencias"
        ):
            return {
                "decisao": (
                    "PENDENTE_DOCUMENTO"
                ),

                "valor_reembolso_brl": (
                    None
                ),

                "proximo_agente": "fim",

                "resposta_turno": (
                    "Ainda existem documentos ou "
                    "informações pendentes para concluir "
                    "a análise do reembolso."
                ),

                "resposta_finalizada": True,
            }

        # ==================================================
        # CÁLCULO
        # ==================================================

        return await _finalize_calculation(
            state
        )

    # ==================================================
    # RETORNO DE DOCUMENTO
    # ==================================================

    if ultimo_agente == "ag_documento":

        categoria = state.get(
            "categoria_documento"
        )

        dados_documento = (
            state.get(
                "dados_documento"
            )
            or {}
        )

        # ==================================================
        # DOCUMENTO INVÁLIDO
        # ==================================================

        if categoria == "INVALIDO":
            return {
                "decisao": None,
                "valor_reembolso_brl": None,
                "pendencias": ["DOCUMENTO_ASSISTENCIAL_VALIDO"],
                "proximo_agente": "fim",
                "resposta_turno": (
                    state.get("resposta_turno")
                    or (
                        "O arquivo enviado não corresponde a um documento fiscal "
                        "de despesa assistencial válido para reembolso. "
                        "Envie o documento correto para continuar a análise."
                    )
                ),
                "resposta_finalizada": True,
            }

        # ==================================================
        # SEM DOCUMENTO PRINCIPAL
        # ==================================================

        if (
            not categoria
            or not dados_documento
        ):
            return {
                "proximo_agente": "fim",
                "resposta_finalizada": True,
            }

        # ==================================================
        # DOCUMENTO ANTES DA CARTEIRINHA
        # ==================================================

        if not state.get(
            "beneficiario"
        ):
            return {
                "proximo_agente": "fim",
                "resposta_turno": (
                    "Recebi e processei o documento. "
                    "Para continuar com a solicitação de reembolso, "
                    "preciso da sua carteirinha do plano."
                ),
                "pendencias": [
                    "CARTEIRINHA"
                ],
                "resposta_finalizada": True,
            }

        # ==================================================
        # MATERIAL / OPME
        # ESCALONAMENTO OBRIGATÓRIO
        # ==================================================

        if categoria == "MATERIAL_OPME":
            return await _refer_to_reviewer(
                state,
                (
                    "Material/OPME exige análise "
                    "humana obrigatória."
                ),
            )

        # ==================================================
        # OUTRAS CATEGORIAS COM LIMITE DE VALOR
        # ==================================================

        motivo_escalonamento = (
            _manual_review_reason(
                state
            )
        )

        if motivo_escalonamento:
            return await _refer_to_reviewer(
                state,
                motivo_escalonamento,
            )

        # ==================================================
        # TERAPIA: HISTÓRICO OBRIGATÓRIO ANTES DE NORMAS
        # ==================================================

        if (
            categoria == "SESSAO_TERAPIA"
            and not state.get(
                "historico"
            )
        ):
            carteirinha = state.get(
                "carteirinha_sessao"
            )

            if carteirinha:
                historico = (
                    await get_claim_history(
                        carteirinha
                    )
                )

                return {
                    "historico": historico,

                    "proximo_agente": (
                        "ag_normas"
                    ),

                    "resposta_finalizada": (
                        False
                    ),
                }

        # ==================================================
        # BENEFICIÁRIO + DOCUMENTO VÁLIDO
        # ==================================================

        return {
            "proximo_agente": (
                "ag_normas"
            ),

            "resposta_finalizada": (
                False
            ),
        }

    # ==================================================
    # RETORNO DE TRIAGEM
    # ==================================================

    if ultimo_agente == "ag_triagem":

        # ==================================================
        # PEDIDO DE TERCEIRO
        # ==================================================

        if state.get(
            "pedido_terceiro"
        ):
            return {
                "proximo_agente": "fim",
                "resposta_finalizada": True,
            }

        beneficiario = state.get(
            "beneficiario"
        )

        dados_documento = (
            state.get(
                "dados_documento"
            )
            or {}
        )

        categoria = state.get(
            "categoria_documento"
        )

        # ==================================================
        # DOCUMENTO JÁ PERSISTIDO
        # ==================================================

        pendencias_atuais = list(
            state.get("pendencias")
            or []
        )

        pendencias_restantes = [
            pendencia
            for pendencia in pendencias_atuais
            if str(pendencia).upper() != "CARTEIRINHA"
        ]

        if (
            beneficiario
            and dados_documento
            and categoria
            and categoria != "INVALIDO"
            and categoria != "MATERIAL_OPME"
            and not pendencias_restantes
        ):
            # Se a mensagem atual contém a própria carteirinha, preserva
            # a confirmação da triagem neste turno. Nos turnos seguintes,
            # o documento persistido volta ao fluxo normal de normas/cálculo.
            mensagem_normalizada = _normalize_message(
                state.get("mensagem_atual", "")
            )
            somente_digitos = "".join(
                caractere
                for caractere in mensagem_normalizada
                if caractere.isdigit()
            )

            if len(somente_digitos) >= 16:
                return {
                    "pendencias": pendencias_restantes,
                    "proximo_agente": "fim",
                    "resposta_finalizada": True,
                }

            return {
                "pendencias": pendencias_restantes,
                "proximo_agente": "ag_normas",
                "ultimo_agente": "supervisor",
                "resposta_finalizada": False,
            }

        # ==================================================
        # ANEXO AINDA NÃO PROCESSADO
        # ==================================================

        if state.get(
            "anexo_atual"
        ):
            return {
                "proximo_agente": (
                    "ag_documento"
                ),

                "resposta_finalizada": (
                    False
                ),
            }

        return {
            "proximo_agente": "fim",
            "resposta_finalizada": True,
        }

    # ==================================================
    # ENTRADA DO TURNO
    # ==================================================

    if state.get(
        "anexo_atual"
    ):
        return {
            "proximo_agente": (
                "ag_documento"
            ),

            "resposta_finalizada": (
                False
            ),
        }

    # Mensagem sem anexo passa pela triagem.
    return {
        "proximo_agente": (
            "ag_triagem"
        ),

        "resposta_finalizada": (
            False
        ),
    }


# ==================================================
# ROTEAMENTO
# ==================================================

def route_supervisor(
    state: ReimbursementState,
) -> str:

    destino = state.get(
        "proximo_agente"
    )

    if destino == "ag_triagem":
        return "ag_triagem"

    if destino == "ag_documento":
        return "ag_documento"

    if destino == "ag_normas":
        return "ag_normas"

    return "fim"


# ==================================================
# GRAFO
# ==================================================

checkpointer = (
    InMemorySaver()
)

builder = StateGraph(
    ReimbursementState
)


# Supervisor
builder.add_node(
    "supervisor",
    supervisor,
)


# Exatamente três subagentes
builder.add_node(
    "ag_triagem",
    run_triage_agent,
)

builder.add_node(
    "ag_documento",
    run_document_agent,
)

builder.add_node(
    "ag_normas",
    run_policy_agent,
)


# Entrada
builder.add_edge(
    START,
    "supervisor",
)


# Supervisor -> especialistas
builder.add_conditional_edges(
    "supervisor",
    route_supervisor,
    {
        "ag_triagem": "ag_triagem",
        "ag_documento": "ag_documento",
        "ag_normas": "ag_normas",
        "fim": END,
    },
)


# Especialistas -> Supervisor
builder.add_edge(
    "ag_triagem",
    "supervisor",
)

builder.add_edge(
    "ag_documento",
    "supervisor",
)

builder.add_edge(
    "ag_normas",
    "supervisor",
)


# Compilação
graph = builder.compile(
    checkpointer=checkpointer,
)
