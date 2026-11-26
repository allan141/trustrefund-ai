from __future__ import annotations

import re
import unicodedata


def _normalize(texto: str) -> str:
    texto = unicodedata.normalize(
        "NFKD",
        texto,
    )

    texto = "".join(
        caractere
        for caractere in texto
        if not unicodedata.combining(caractere)
    )

    texto = texto.lower()

    texto = re.sub(
        r"\s+",
        " ",
        texto,
    )

    return texto.strip()


def _citation_variants(
    referencia: str,
) -> list[str]:
    referencia_norm = _normalize(
        referencia
    )

    variantes = {
        referencia_norm,
    }

    match_artigo = re.search(
        r"\bart(?:igo|\.)?[-\s]*(\d+)\b",
        referencia_norm,
    )

    if match_artigo:
        numero = match_artigo.group(1)

        variantes.update(
            {
                f"art. {numero}",
                f"art.{numero}",
                f"art {numero}",
                f"artigo {numero}",
            }
        )

    match_nt = re.search(
        r"\bnt[-\s]?0*(\d+)\b",
        referencia_norm,
    )

    if match_nt:
        numero = match_nt.group(1)

        variantes.update(
            {
                f"nt-{int(numero):02d}",
                f"nt {int(numero):02d}",
                f"nota tecnica {int(numero):02d}",
                f"nota tecnica {int(numero)}",
            }
        )

    if circular := re.fullmatch(r"circ-(\d+)-(\d{4})", referencia_norm):
        number, year = circular.groups()
        variantes.update({f"circular {number}/{year}", f"circular normativa {number}/{year}"})
    if re.fullmatch(r"tuss-\d{8}", referencia_norm):
        variantes.add(referencia_norm.removeprefix("tuss-"))

    return list(variantes)


def validate_candidate_rules(
    candidatas: list[str],
    regras_recuperadas: list[dict],
    codigo_procedimento: str | None = None,
) -> list[str]:

    codigo_caso = None

    if codigo_procedimento:
        codigo_limpo = re.sub(
            r"\D",
            "",
            str(codigo_procedimento),
        )

        if len(codigo_limpo) == 8:
            codigo_caso = codigo_limpo

    validadas: list[str] = []

    for candidata in candidatas:
        if not candidata.strip():
            continue
        variantes = _citation_variants(
            candidata
        )

        candidata_valida = False

        for regra in regras_recuperadas:
            texto_original = str(
                regra.get("texto", "")
            )

            texto_norm = _normalize(
                texto_original
            )

            for variante in variantes:
                inicio_busca = 0

                while True:
                    match = re.search(
                        rf"(?<!\w){re.escape(variante)}(?!\w)",
                        texto_norm[inicio_busca:],
                    )

                    if match is None:
                        break
                    posicao = inicio_busca + match.start()

                    # Analisa somente a região próxima
                    # da referência normativa.
                    inicio = max(
                        0,
                        posicao - 300,
                    )

                    fim = min(
                        len(texto_norm),
                        posicao
                        + len(variante)
                        + 300,
                    )

                    janela = texto_norm[
                        inicio:fim
                    ]

                    codigos_na_janela = set(
                        re.findall(
                            r"\b\d{8}\b",
                            janela,
                        )
                    )

                    # Caso sem TUSS:
                    # existência da referência basta.
                    if not codigo_caso:
                        candidata_valida = True
                        break

                    # Regra geral:
                    # nenhum TUSS próximo da referência.
                    if not codigos_na_janela:
                        candidata_valida = True
                        break

                    # Existe TUSS próximo.
                    # A referência só pode ser usada
                    # se o TUSS do caso estiver nessa
                    # mesma região.
                    if codigo_caso in codigos_na_janela:
                        candidata_valida = True
                        break

                    # Caso contrário, a referência está
                    # associada localmente a outro
                    # procedimento e é rejeitada.

                    inicio_busca = (
                        posicao
                        + len(variante)
                    )

                if candidata_valida:
                    break

            if candidata_valida:
                break

        if candidata_valida:
            validadas.append(
                candidata
            )

    # Remove duplicados mantendo a ordem.
    return list(
        dict.fromkeys(
            validadas
        )
    )


def validate_procedure_code(
    codigo_procedimento: str | None,
    regras_recuperadas: list[dict],
) -> str | None:
    if not codigo_procedimento:
        return None

    codigo = re.sub(
        r"\D",
        "",
        str(codigo_procedimento),
    )

    if len(codigo) != 8:
        return None

    contexto = "\n".join(
        str(regra.get("texto", ""))
        for regra in regras_recuperadas
    )

    if not re.search(rf"\b{codigo}\b", contexto):
        return None

    return f"TUSS-{codigo}"
