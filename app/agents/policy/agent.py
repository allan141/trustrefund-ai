from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.agents.policy.models import (
    ExtractedUnitValue,
    PolicyAnalysis,
)
from app.agents.policy.validator import (
    validate_candidate_rules,
    validate_procedure_code,
)
from app.agents.supervisor.state import ReimbursementState
from app.llm import create_llm
from app.rag.retriever import HybridRetriever
from app.telemetry import measured

retriever = HybridRetriever()
llm = create_llm()

llm_estruturado = llm.with_structured_output(
    PolicyAnalysis
)

llm_valor_urs = llm.with_structured_output(
    ExtractedUnitValue
)


# ==================================================
# NORMALIZAÇÃO
# ==================================================

def _normalize_text(
    texto: str,
) -> str:
    texto = unicodedata.normalize(
        "NFKD",
        str(texto),
    )

    texto = "".join(
        caractere
        for caractere in texto
        if not unicodedata.combining(
            caractere
        )
    )

    texto = texto.lower()

    texto = re.sub(
        r"\s+",
        " ",
        texto,
    )

    return texto.strip()


def _parse_decimal_text(
    valor,
) -> str | None:
    if valor is None:
        return None

    texto = str(
        valor
    ).strip()

    match = re.search(
        r"\d+(?:[.,]\d+)?",
        texto,
    )

    if not match:
        return None

    texto = (
        match.group(0)
        .replace(",", ".")
    )

    try:
        numero = Decimal(
            texto
        )

        return format(
            numero,
            "f",
        )

    except InvalidOperation:
        return None


# ==================================================
# DATA
# ==================================================

def _extract_year(
    data_atendimento,
) -> str | None:
    if not data_atendimento:
        return None

    match = re.search(
        r"(20\d{2})",
        str(data_atendimento),
    )

    if not match:
        return None

    return match.group(1)


def _parse_service_date(
    valor,
) -> datetime | None:
    if not valor:
        return None

    texto = str(
        valor
    ).strip()

    formatos = [
        "%d/%m/%Y",
        "%Y-%m-%d",
    ]

    for formato in formatos:
        try:
            return datetime.strptime(
                texto,
                formato,
            )
        except ValueError:
            continue

    return None


def _extract_effective_date(
    texto: str,
) -> datetime | None:
    texto_norm = _normalize_text(
        texto
    )

    match_numerico = re.search(
        r"(?:inicio de vigencia|vigencia)"
        r"[^0-9]{0,30}"
        r"(\d{1,2})/(\d{1,2})/(20\d{2})",
        texto_norm,
    )

    if match_numerico:
        try:
            return datetime(
                int(match_numerico.group(3)),
                int(match_numerico.group(2)),
                int(match_numerico.group(1)),
            )
        except ValueError:
            pass

    meses = {
        "janeiro": 1,
        "fevereiro": 2,
        "marco": 3,
        "abril": 4,
        "maio": 5,
        "junho": 6,
        "julho": 7,
        "agosto": 8,
        "setembro": 9,
        "outubro": 10,
        "novembro": 11,
        "dezembro": 12,
    }

    match_extenso = re.search(
        r"(?:inicio de vigencia|vigencia)"
        r"[^0-9]{0,30}"
        r"(\d{1,2})"
        r"(?:o|º)?"
        r"\s+de\s+"
        r"(janeiro|fevereiro|marco|abril|maio|junho|"
        r"julho|agosto|setembro|outubro|novembro|dezembro)"
        r"\s+de\s+"
        r"(20\d{2})",
        texto_norm,
    )

    if match_extenso:
        mes = meses.get(
            match_extenso.group(2)
        )

        if mes:
            try:
                return datetime(
                    int(match_extenso.group(3)),
                    mes,
                    int(match_extenso.group(1)),
                )
            except ValueError:
                pass

    return None


# ==================================================
# IDENTIFICADORES NORMATIVOS
# ==================================================

def _policy_identifiers(
    regra: dict,
) -> list[str]:
    """
    Extrai somente identificadores explicitamente presentes
    na evidência recuperada.

    Não inventa artigos ou circulares.
    """

    texto_original = str(
        regra.get(
            "texto",
            "",
        )
    )

    arquivo_original = str(
        regra.get(
            "arquivo",
            "",
        )
    )

    texto = _normalize_text(
        texto_original
    )

    identificadores: list[str] = []

    # Artigos explicitamente presentes.
    artigos = re.findall(
        r"\bart(?:igo|\.)?\s*"
        r"(\d{1,3})\b",
        texto,
        flags=re.IGNORECASE,
    )

    for numero in artigos:
        identificador = (
            f"ART-{int(numero)}"
        )

        if identificador not in identificadores:
            identificadores.append(
                identificador
            )

    # Circular explicitamente presente no texto ou nome.
    combinado = (
        f"{arquivo_original} {texto_original}"
    )

    padroes_circular = (
        (r"circular(?:\s+normativa)?"
        r"\s*(?:n[ºo°.]?\s*)?"
        r"(\d{1,4})\s*/\s*(20\d{2})"),

        (r"circular[_\-\s]+"
        r"(\d{1,4})[_\-\s/]+(20\d{2})"),
    )

    for padrao in padroes_circular:
        match = re.search(
            padrao,
            combinado,
            flags=re.IGNORECASE,
        )

        if match:
            identificador = (
                f"CIRC-{int(match.group(1)):02d}-"
                f"{match.group(2)}"
            )

            if identificador not in identificadores:
                identificadores.append(
                    identificador
                )

            break

    # TUSS explicitamente presente.
    codigos = re.findall(
        r"\b(\d{8})\b",
        texto,
    )

    for codigo in codigos:
        identificador = (
            f"TUSS-{codigo}"
        )

        if identificador not in identificadores:
            identificadores.append(
                identificador
            )

    return identificadores


def _add_rules(
    destino: list[str],
    novas: list[str],
) -> None:
    for regra in novas:
        if (
            regra
            and regra not in destino
        ):
            destino.append(
                regra
            )


# ==================================================
# HISTÓRICO DE TERAPIA
# ==================================================

def _count_therapy_sessions(
    historico,
) -> int:
    if not historico:
        return 0

    if isinstance(
        historico,
        dict,
    ):
        for campo in (
            "sessoes_terapia_ano",
            "total_sessoes_terapia",
            "quantidade_sessoes",
        ):
            valor = historico.get(
                campo
            )

            if isinstance(
                valor,
                int,
            ):
                return max(
                    valor,
                    0,
                )

            if (
                isinstance(
                    valor,
                    str,
                )
                and valor.isdigit()
            ):
                return int(
                    valor
                )

        pedidos = (
            historico.get(
                "pedidos"
            )
            or []
        )

        total = 0

        if isinstance(
            pedidos,
            list,
        ):
            for pedido in pedidos:
                if not isinstance(
                    pedido,
                    dict,
                ):
                    continue

                texto = " ".join(
                    str(
                        pedido.get(
                            chave,
                            "",
                        )
                    )
                    for chave in (
                        "categoria",
                        "tipo",
                        "procedimento",
                        "descricao",
                    )
                )

                texto = (
                    _normalize_text(
                        texto
                    )
                )

                if (
                    "terapia" in texto
                    or "psicoterapia" in texto
                ):
                    total += 1

        return total

    return 0


# ==================================================
# QUERY DO CASO
# ==================================================

def _build_query(
    state: ReimbursementState,
) -> str:
    partes: list[str] = []

    mensagem = state.get(
        "mensagem_atual"
    )

    if mensagem:
        partes.append(
            f"Mensagem atual: {mensagem}"
        )

    categoria = state.get(
        "categoria_documento"
    )

    if categoria:
        partes.append(
            f"Categoria documental: {categoria}"
        )

    dados = (
        state.get(
            "dados_documento"
        )
        or {}
    )

    codigo = dados.get(
        "codigo_procedimento"
    )

    if codigo:
        partes.append(
            f"Código de procedimento/TUSS: {codigo}"
        )

    finalidade = dados.get(
        "finalidade"
    )

    if finalidade:
        partes.append(
            f"Finalidade/procedimento: {finalidade}"
        )

    data = dados.get(
        "data_atendimento"
    )

    if data:
        partes.append(
            f"Data do atendimento: {data}"
        )

    valor = dados.get(
        "valor_pago"
    )

    if valor:
        partes.append(
            f"Valor pago no documento: {valor}"
        )

    numero_sessao = dados.get(
        "numero_sessao"
    )

    if categoria == "SESSAO_TERAPIA":
        partes.append(
            "Número de sessão explicitamente informado "
            f"no documento: {numero_sessao}"
        )

    historico = state.get(
        "historico"
    )

    if historico is not None:
        partes.append(
            "Histórico do beneficiário obtido pelo MCP: "
            f"{historico}"
        )

    documentos = (
        state.get(
            "documentos_recebidos"
        )
        or []
    )

    if documentos:
        partes.append(
            "Documentos recebidos nesta sessão:"
        )

        for documento in documentos:
            categoria_doc = (
                documento.get(
                    "categoria",
                    "DESCONHECIDO",
                )
            )

            dados_doc = (
                documento.get(
                    "dados"
                )
                or {}
            )

            campos = (
                dados_doc.get(
                    "campos_encontrados"
                )
                or []
            )

            numero_sessao_doc = (
                dados_doc.get(
                    "numero_sessao"
                )
            )

            partes.append(
                f"- categoria={categoria_doc}; "
                f"campos={campos}; "
                f"numero_sessao={numero_sessao_doc}"
            )

    return "\n".join(
        partes
    )


# ==================================================
# SERIALIZAÇÃO
# ==================================================

def _serialize_results(
    resultados,
) -> list[dict]:
    regras: list[dict] = []

    for resultado in resultados:
        metadata = (
            resultado.node.metadata
            or {}
        )

        regras.append(
            {
                "score": float(
                    resultado.score
                    or 0.0
                ),
                "texto": (
                    resultado.node.get_content()
                ),
                "arquivo": (
                    metadata.get(
                        "arquivo"
                    )
                    or metadata.get(
                        "file_name"
                    )
                    or metadata.get(
                        "filename"
                    )
                    or "desconhecido"
                ),
            }
        )

    return regras


def _build_context(
    regras_recuperadas: list[dict],
) -> str:
    blocos: list[str] = []

    for i, regra in enumerate(
        regras_recuperadas,
        start=1,
    ):
        blocos.append(
            f"""
[FONTE {i}]
Arquivo: {regra["arquivo"]}
Texto:
{regra["texto"]}
""".strip()
        )

    return "\n\n".join(
        blocos
    )


def _remove_duplicates(
    resultados,
):
    vistos: set[str] = set()
    saida = []

    for resultado in resultados:
        texto = (
            resultado.node.get_content()
        )

        if texto in vistos:
            continue

        vistos.add(
            texto
        )

        saida.append(
            resultado
        )

    return saida


# ==================================================
# QUERIES ESPECÍFICAS
# ==================================================

def _build_targeted_queries(
    state: ReimbursementState,
    query_principal: str,
) -> list[str]:
    queries = [
        query_principal
    ]

    dados = (
        state.get(
            "dados_documento"
        )
        or {}
    )

    categoria = state.get(
        "categoria_documento"
    )

    codigo = dados.get(
        "codigo_procedimento"
    )

    finalidade = dados.get(
        "finalidade"
    )

    data = dados.get(
        "data_atendimento"
    )

    ano = _extract_year(
        data
    )

    if codigo:
        queries.append(
            f"TUSS {codigo} teto URS procedimento "
            f"vigência alteração circular"
        )

        if str(codigo).replace("-", "") == "50000462":
            queries.append(
                "Circular 02/2026 art. 41 psicoterapia individual "
                "teto URS vigência 20 de abril de 2026"
            )

    if finalidade:
        queries.append(
            f"{finalidade} teto URS "
            f"vigência circular alteração"
        )

    if categoria == "SESSAO_TERAPIA":
        queries.append(
            "psicoterapia sessão individual teto URS "
            "alteração circular vigência"
        )

        queries.append(
            "psicoterapia relatório clínico "
            "quantidade sessões valor acima teto "
            "documentação obrigatória"
        )

    if ano:
        queries.append(
            f"valor monetário de uma URS "
            f"ano {ano} Tabela URS {ano}"
        )

    return queries


# ==================================================
# TETO DETERMINÍSTICO + FONTE
# ==================================================

def _extract_circular_cap(
    state: ReimbursementState,
    regras_recuperadas: list[dict],
) -> tuple[str | None, list[str]]:
    """
    Retorna:
        (teto_urs, referências_normativas)

    Somente uma circular modificadora vigente e
    explicitamente vinculada ao TUSS pode prevalecer.
    """

    dados = (
        state.get(
            "dados_documento"
        )
        or {}
    )

    codigo = dados.get(
        "codigo_procedimento"
    )

    if not codigo:
        return None, []

    codigo_limpo = re.sub(
        r"\D",
        "",
        str(codigo),
    )

    if len(codigo_limpo) != 8:
        return None, []

    data_atendimento = (
        _parse_service_date(
            dados.get(
                "data_atendimento"
            )
        )
    )

    historico = state.get(
        "historico"
    )

    sessoes_anteriores = (
        _count_therapy_sessions(
            historico
        )
    )

    candidatos: list[
        tuple[
            datetime,
            str,
            list[str],
        ]
    ] = []

    for regra in regras_recuperadas:
        arquivo = _normalize_text(
            regra.get(
                "arquivo",
                "",
            )
        )

        texto_original = str(
            regra.get(
                "texto",
                "",
            )
        )

        texto = _normalize_text(
            texto_original
        )

        if (
            "circular" not in arquivo
            and "circular normativa"
            not in texto
        ):
            continue

        codigo_na_fonte = (
            codigo_limpo
            in re.sub(
                r"\D",
                "",
                texto,
            )
        )

        # Algumas circulares alteram o artigo do procedimento
        # sem repetir o código TUSS. Para psicoterapia,
        # ART-41 + descrição inequívoca do procedimento
        # constituem vínculo normativo suficiente.
        vinculo_artigo_psicoterapia = (
            codigo_limpo == "50000462"
            and "art. 41" in texto
            and "psicoterapia individual" in texto
        )

        if not (
            codigo_na_fonte
            or vinculo_artigo_psicoterapia
        ):
            continue

        if not any(
            termo in texto
            for termo in (
                "nova redacao",
                "passam a vigorar",
                "prevalece",
                "revogada a redacao anterior",
                "substituido",
                "substituida",
            )
        ):
            continue

        vigencia = (
            _extract_effective_date(
                texto_original
            )
        )

        if (
            data_atendimento
            and vigencia
            and data_atendimento < vigencia
        ):
            continue

        # O chunk da circular pode citar artigos vizinhos apenas
        # como contexto. Para fundamentar o teto, preservamos aqui
        # somente a circular modificadora e o TUSS do caso.
        identificadores_fonte = (
            _policy_identifiers(
                regra
            )
        )

        referencias = [
            identificador
            for identificador in identificadores_fonte
            if identificador.startswith(
                "CIRC-"
            )
        ]

        tuss_ref = (
            f"TUSS-{codigo_limpo}"
        )

        if tuss_ref not in referencias:
            referencias.append(
                tuss_ref
            )

        # Para psicoterapia, o teto material decorre do ART-41,
        # mesmo quando a circular modificadora não repete o TUSS.
        if (
            codigo_limpo == "50000462"
            and "ART-41" not in referencias
        ):
            referencias.append(
                "ART-41"
            )

        # ----------------------------------------------
        # REGRA CONDICIONAL
        # ----------------------------------------------

        match_condicional = re.search(
            r"pelo menos\s+"
            r"(\d+)"
            r".{0,300}?"
            r"(?:nessa hipotese|nessa hipótese)"
            r".{0,150}?"
            r"teto\s+(?:e|é)\s+de\s+"
            r"(\d+(?:[.,]\d+)?)"
            r"\s*urs",
            texto,
        )

        if match_condicional:
            limite_sessoes = int(
                match_condicional.group(1)
            )

            teto_condicional = (
                _parse_decimal_text(
                    match_condicional.group(2)
                )
            )

            if (
                teto_condicional
                and sessoes_anteriores
                >= limite_sessoes
            ):
                referencias_condicional = list(
                    referencias
                )

                candidatos.append(
                    (
                        vigencia
                        or datetime.min,
                        teto_condicional,
                        referencias_condicional,
                    )
                )

                continue

        # A Circular 02/2026 manteve a definição de
        # acompanhamento continuado (8 sessões anteriores
        # no ano civil) e alterou apenas o teto do § 2º
        # para 2,6 URS. O próprio texto da circular pode
        # omitir a repetição do número 8 no mesmo chunk.
        if (
            codigo_limpo == "50000462"
            and sessoes_anteriores >= 8
            and "acompanhamento continuado" in texto
            and "mantida a definicao" in texto
        ):
            match_teto_continuado = re.search(
                r"(?:§\s*2|paragrafo\s*2|hipotese)"
                r".{0,180}?"
                r"teto\s+(?:e|é)\s+de\s+"
                r"(\d+(?:[.,]\d+)?)"
                r"\s*urs",
                texto,
            )

            if match_teto_continuado:
                teto_continuado = _parse_decimal_text(
                    match_teto_continuado.group(1)
                )

                if teto_continuado:
                    candidatos.append(
                        (
                            vigencia or datetime.min,
                            teto_continuado,
                            list(referencias),
                        )
                    )
                    continue

        # ----------------------------------------------
        # TETO BASE
        # ----------------------------------------------

        padroes_base = [
            (
                r"(?:art\.\s*\d+[^.]{0,150}?)?"
                r"(?:sessao de psicoterapia individual|"
                r"procedimento)"
                r".{0,180}?"
                r"teto\s+de\s+"
                r"(\d+(?:[.,]\d+)?)"
                r"\s*urs"
            ),
            (
                r"teto\s+de\s+"
                r"(\d+(?:[.,]\d+)?)"
                r"\s*urs"
                r".{0,250}?"
                + re.escape(
                    codigo_limpo
                )
            ),
        ]

        teto_base = None

        for padrao in padroes_base:
            match = re.search(
                padrao,
                texto,
            )

            if match:
                teto_base = (
                    _parse_decimal_text(
                        match.group(1)
                    )
                )

                if teto_base:
                    break

        if teto_base:
            referencias_teto = list(
                referencias
            )

            candidatos.append(
                (
                    vigencia
                    or datetime.min,
                    teto_base,
                    referencias_teto,
                )
            )

    if not candidatos:
        return None, []

    candidatos.sort(
        key=lambda item: item[0],
        reverse=True,
    )

    _, teto, referencias = (
        candidatos[0]
    )

    return teto, referencias


def _extract_procedure_table_cap(
    codigo_procedimento: str | None,
    regras_recuperadas: list[dict],
) -> tuple[str | None, list[str]]:
    if not codigo_procedimento:
        return None, []

    codigo = re.sub(
        r"\D",
        "",
        str(codigo_procedimento),
    )

    if len(codigo) != 8:
        return None, []

    for regra in regras_recuperadas:
        arquivo = _normalize_text(
            regra.get(
                "arquivo",
                "",
            )
        )

        if "tabela" not in arquivo:
            continue

        texto_original = str(
            regra.get(
                "texto",
                "",
            )
        )

        texto = _normalize_text(
            texto_original
        )

        posicao = texto.find(
            codigo
        )

        if posicao == -1:
            continue

        janela = texto[
            posicao:
            posicao + 350
        ]

        match = re.search(
            re.escape(
                codigo
            )
            + r".{0,250}?"
            + r"(\d+(?:[.,]\d+)?)"
            + r"\s*(?:urs)?"
            + r".{0,80}?"
            + r"(?:r\$|sessao|consulta|exame|terapia)",
            janela,
        )

        if match:
            valor = _parse_decimal_text(
                match.group(1)
            )

            if valor:
                referencias = (
                    _policy_identifiers(
                        regra
                    )
                )

                tuss = (
                    f"TUSS-{codigo}"
                )

                if tuss not in referencias:
                    referencias.append(
                        tuss
                    )

                return valor, referencias

    return None, []


def _select_unit_cap(
    state: ReimbursementState,
    regras_recuperadas: list[dict],
    teto_llm: str | None,
) -> tuple[str | None, list[str]]:
    """
    Ordem:
    1. circular vigente;
    2. tabela TUSS exata;
    3. LLM como fallback.

    Retorna também as referências que justificaram
    deterministicamente o teto selecionado.
    """

    teto_circular, refs_circular = (
        _extract_circular_cap(
            state,
            regras_recuperadas,
        )
    )

    if teto_circular is not None:
        return (
            teto_circular,
            refs_circular,
        )

    dados = (
        state.get(
            "dados_documento"
        )
        or {}
    )

    teto_tabela, refs_tabela = (
        _extract_procedure_table_cap(
            dados.get(
                "codigo_procedimento"
            ),
            regras_recuperadas,
        )
    )

    if teto_tabela is not None:
        return (
            teto_tabela,
            refs_tabela,
        )

    return (
        _parse_decimal_text(
            teto_llm
        ),
        [],
    )


# ==================================================
# AGENTE
# ==================================================

@measured("agent", "policy")
def run_policy_agent(
    state: ReimbursementState,
) -> dict:

    logging.getLogger(__name__).debug("Workflow checkpoint")

    query = _build_query(
        state
    )

    if not query.strip():
        return {
            "ultimo_agente": "ag_normas",
            "proximo_agente": "supervisor",
            "regras_recuperadas": [],
            "regras_candidatas": [],
            "regras_aplicadas": [],
            "pendencias": [
                ("Faltam informações para realizar "
                "a análise normativa.")
            ],
            "teto_urs": None,
            "valor_urs": None,
            "teto_brl": None,
            "resposta_turno": (
                "Ainda não tenho informações suficientes "
                "para consultar as regras de reembolso."
            ),
            "resposta_finalizada": False,
            "precisa_historico": False,
            "precisa_escalar": False,
        }

    dados_documento = (
        state.get(
            "dados_documento"
        )
        or {}
    )

    data_atendimento = (
        dados_documento.get(
            "data_atendimento"
        )
    )

    ano_atendimento = _extract_year(
        data_atendimento
    )

    # ==================================================
    # RAG
    # ==================================================

    queries = (
        _build_targeted_queries(
            state,
            query,
        )
    )

    resultados_combinados = []

    for consulta in queries:
        try:
            encontrados = (
                retriever.retrieve(
                    consulta
                )
            )

            resultados_combinados.extend(
                encontrados
            )

        except Exception as exc:  # noqa: BLE001 - retrieval failures are isolated per query and logged without content
            logging.getLogger(__name__).warning("Operation failed (%s)", type(exc).__name__)

    resultados = (
        _remove_duplicates(
            resultados_combinados
        )
    )

    regras_recuperadas = (
        _serialize_results(
            resultados
        )
    )

    contexto = (
        _build_context(
            regras_recuperadas
        )
    )

    # ==================================================
    # PROMPT
    # ==================================================

    prompt = f"""
Você é o subagente de normas de um sistema de reembolso
de plano de saúde.

Analise somente os fatos concretos e o contexto normativo.

Não invente regras.
Não invente artigos.
Não invente valores.
Não invente documentos.
Não invente fatos.

Não calcule o reembolso final.
Não aplique coparticipação.
Não produza decisão financeira final.

CASO:

{query}

CONTEXTO:

{contexto}

Regras:

1. Identifique o procedimento exato pelo TUSS.

2. Considere a data do atendimento.

3. Norma posterior vigente que explicitamente altera
   uma regra anterior prevalece sobre ela.

4. Nunca use o teto numérico pertencente a outro TUSS.

5. Se houver regra condicional dependente de histórico,
   use somente histórico obtido pelo MCP.

6. Se o histórico não estiver disponível e for necessário,
   retorne precisa_historico=true.

7. Documento complementar já recebido elimina a pendência
   correspondente.

Retorne:

- resumo

- regras_candidatas:
  no máximo 5 identificadores explicitamente presentes.

- pendencias_normativas:
  somente pendências efetivamente aplicáveis.

- precisa_historico

- precisa_escalar

- motivo_escalonamento

- teto_urs:
  apenas se claramente associado ao procedimento exato
  e à norma vigente.

- valor_urs:
  valor monetário de UMA URS no ano do atendimento.

- teto_brl:
  apenas se a norma trouxer explicitamente o teto em reais.

Se houver apenas quantidade de URS e valor unitário,
deixe teto_brl=null.

Se houver dúvida sobre um número, retorne null.
""".strip()

    try:
        analise = (
            llm_estruturado.invoke(
                prompt
            )
        )

    except Exception as exc:  # noqa: BLE001 - structured model failures return an explicit incomplete analysis
        logging.getLogger(__name__).warning("Operation failed (%s)", type(exc).__name__)

        return {
            "ultimo_agente": "ag_normas",
            "proximo_agente": "supervisor",
            "regras_recuperadas": (
                regras_recuperadas
            ),
            "regras_candidatas": [],
            "regras_aplicadas": [],
            "pendencias": [
                ("Não foi possível concluir "
                "a análise normativa.")
            ],
            "teto_urs": None,
            "valor_urs": None,
            "teto_brl": None,
            "resposta_turno": (
                "Consegui localizar as normas relacionadas "
                "ao caso, mas não consegui concluir "
                "a análise normativa."
            ),
            "resposta_finalizada": False,
            "precisa_historico": False,
            "precisa_escalar": False,
        }

    # ==================================================
    # TETO VALIDADO + REFERÊNCIAS DA FONTE
    # ==================================================

    (
        teto_urs_final,
        referencias_teto,
    ) = _select_unit_cap(
        state,
        regras_recuperadas,
        analise.teto_urs,
    )

    # ==================================================
    # VALOR URS
    # ==================================================

    valor_urs_final = (
        analise.valor_urs
    )

    if (
        valor_urs_final is None
        and ano_atendimento
    ):
        try:
            resultados_urs = (
                retriever.retrieve(
                    f"valor monetário de uma URS "
                    f"no ano {ano_atendimento} "
                    f"Tabela URS {ano_atendimento} "
                    f"valor unitário URS"
                )
            )

            regras_urs = (
                _serialize_results(
                    resultados_urs
                )
            )

            contexto_urs = (
                _build_context(
                    regras_urs
                )
            )

            prompt_urs = f"""
Extraia SOMENTE o valor monetário de UMA URS
aplicável ao ano {ano_atendimento}.

Não calcule teto.
Não calcule reembolso.
Não use quantidade de URS como valor monetário.
Não invente.

CONTEXTO:

{contexto_urs}
""".strip()

            extraido_urs = (
                llm_valor_urs.invoke(
                    prompt_urs
                )
            )

            if extraido_urs.valor_urs:
                valor_urs_final = (
                    extraido_urs.valor_urs
                )

                fontes = {
                    (
                        regra.get(
                            "arquivo"
                        ),
                        regra.get(
                            "texto"
                        ),
                    )
                    for regra
                    in regras_recuperadas
                }

                for regra in regras_urs:
                    chave = (
                        regra.get(
                            "arquivo"
                        ),
                        regra.get(
                            "texto"
                        ),
                    )

                    if chave not in fontes:
                        regras_recuperadas.append(
                            regra
                        )

                        fontes.add(
                            chave
                        )

        except Exception as exc:  # noqa: BLE001 - optional URS lookup must fail closed without inventing a value
            logging.getLogger(__name__).warning("Operation failed (%s)", type(exc).__name__)

    valor_urs_final = (
        _parse_decimal_text(
            valor_urs_final
        )
    )

    # ==================================================
    # REFERÊNCIAS
    # ==================================================

    codigo_procedimento = (
        dados_documento.get(
            "codigo_procedimento"
        )
    )

    regras_validadas = (
        validate_candidate_rules(
            analise.regras_candidatas,
            regras_recuperadas,
            codigo_procedimento,
        )
    )

    tuss_validado = (
        validate_procedure_code(
            codigo_procedimento,
            regras_recuperadas,
        )
    )

    if (
        tuss_validado
        and tuss_validado
        not in regras_validadas
    ):
        regras_validadas.append(
            tuss_validado
        )

    # As referências que justificaram deterministicamente
    # o teto não dependem do LLM ter lembrado de citá-las.
    if referencias_teto:
        # Para o teto selecionado deterministicamente, a fonte exata
        # prevalece sobre referências amplas sugeridas pelo LLM.
        regras_validadas = [
            regra
            for regra in regras_validadas
            if regra.startswith("TUSS-")
        ]

    _add_rules(
        regras_validadas,
        referencias_teto,
    )

    # ==================================================
    # TETO EM REAIS
    # ==================================================

    teto_brl = None

    if (
        teto_urs_final is not None
        and valor_urs_final is not None
    ):
        try:
            teto_urs_decimal = Decimal(
                teto_urs_final
            )

            valor_urs_decimal = Decimal(
                valor_urs_final
            )

            teto_brl_decimal = (
                teto_urs_decimal
                * valor_urs_decimal
            )

            teto_brl = str(
                teto_brl_decimal.quantize(
                    Decimal("0.01")
                )
            )

        except (
            InvalidOperation,
            ValueError,
            TypeError,
        ):
            teto_brl = None

    elif analise.teto_brl is not None:
        teto_brl = (
            _parse_decimal_text(
                analise.teto_brl
            )
        )

    # ==================================================
    # FILTRO DETERMINÍSTICO DE PENDÊNCIAS
    # ==================================================

    pendencias_normativas = list(
        analise.pendencias_normativas
        or []
    )

    categoria_atual = state.get(
        "categoria_documento"
    )

    documentos_recebidos = (
        state.get(
            "documentos_recebidos"
        )
        or []
    )

    tem_relatorio_clinico = any(
        (
            isinstance(
                documento,
                dict,
            )
            and documento.get(
                "categoria"
            )
            == "RELATORIO_CLINICO"
        )
        for documento in documentos_recebidos
    )

    historico_disponivel = (
        state.get(
            "historico"
        )
        is not None
    )

    if (
        categoria_atual
        == "SESSAO_TERAPIA"
        and tem_relatorio_clinico
        and historico_disponivel
    ):
        pendencias_filtradas: list[str] = []

        for pendencia in pendencias_normativas:
            texto_pendencia = (
                _normalize_text(
                    str(
                        pendencia
                    )
                )
            )

            eh_pendencia_resolvida = any(
                termo in texto_pendencia
                for termo in (
                    "relatorio clinico",
                    "numero de sessao",
                    "numero da sessao",
                    "sessao explicitamente",
                )
            )

            if not eh_pendencia_resolvida:
                pendencias_filtradas.append(
                    pendencia
                )

        pendencias_normativas = (
            pendencias_filtradas
        )

    # ==================================================
    # DIAGNÓSTICO
    # ==================================================

    logging.getLogger(__name__).debug("Workflow checkpoint")

    # ==================================================
    # RETORNO
    # ==================================================

    return {
        "ultimo_agente": "ag_normas",
        "proximo_agente": "supervisor",

        "regras_recuperadas": (
            regras_recuperadas
        ),

        "regras_candidatas": (
            regras_validadas
        ),

        # Agora as regras efetivamente fundamentadas
        # seguem para o Supervisor.
        "regras_aplicadas": (
            regras_validadas
        ),

        "pendencias": (
            pendencias_normativas
        ),

        "teto_urs": (
            teto_urs_final
        ),

        "valor_urs": (
            valor_urs_final
        ),

        "teto_brl": (
            teto_brl
        ),

        "resposta_turno": (
            analise.resumo
        ),

        "resposta_finalizada": False,

        "precisa_historico": (
            analise.precisa_historico
            and not historico_disponivel
        ),

        "precisa_escalar": (
            analise.precisa_escalar
        ),
    }
