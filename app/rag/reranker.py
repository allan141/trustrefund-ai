from __future__ import annotations

import re

from llama_index.core.schema import NodeWithScore


class DeterministicReranker:
    def __init__(self, top_n: int = 5):
        self.top_n = top_n

    @staticmethod
    def _normalize(texto: str) -> str:
        return texto.lower().strip()

    @staticmethod
    def _tokens(texto: str) -> set[str]:
        return set(
            re.findall(
                r"[a-zA-ZÀ-ÿ0-9_-]+",
                texto.lower(),
            )
        )

    def _score_extra(
        self,
        query: str,
        texto: str,
    ) -> float:
        query_norm = self._normalize(query)
        texto_norm = self._normalize(texto)

        score = 0.0

        # 1. Frase completa aparece no chunk
        if query_norm and query_norm in texto_norm:
            score += 5.0

        query_tokens = self._tokens(query)
        texto_tokens = self._tokens(texto)

        if query_tokens:
            overlap = len(
                query_tokens.intersection(texto_tokens)
            ) / len(query_tokens)

            score += overlap * 2.0

        # 2. Identificadores numéricos exatos:
        # TUSS, número de artigo, circular etc.
        # 2. Identificadores numéricos exatos.
        numeros_query = re.findall(
            r"\b\d{4,}\b",
            query,
        )

        for numero in numeros_query:
            if numero in texto:

                # Código TUSS normalmente possui 8 dígitos.
                # Encontrar exatamente o código solicitado
                # deve ter prioridade muito alta.
                if len(numero) == 8:
                    score += 50.0
                else:
                    score += 8.0

        # Se a consulta possui um TUSS exato, bonifica
        # chunks que contenham explicitamente "TUSS"
        # junto com o código solicitado.
        codigos_tuss = re.findall(
            r"\b\d{8}\b",
            query,
        )

        for codigo in codigos_tuss:
            if (
                codigo in texto
                and "tuss" in texto_norm
            ):
                score += 10.0

        # 3. Referências normativas curtas.
        referencias = re.findall(
            r"\b(?:art\.?|artigo|tuss|nt)[\s\-]*\d+\b",
            query_norm,
        )

        for referencia in referencias:
            if referencia in texto_norm:
                score += 4.0

        # 4. Perguntas relacionadas a documentação.
        #
        # Quando a pergunta busca saber quais documentos/campos
        # são necessários, favorecemos trechos da NT-02 que
        # descrevem os requisitos documentais.
        termos_documentais = {
            "documento",
            "documentos",
            "documentação",
            "necessário",
            "necessários",
            "exigido",
            "exigida",
            "exigência",
            "recibo",
            "nota",
            "fiscal",
            "assinatura",
            "carimbo",
            "cpf",
            "prestador",
        }

        termos_query = query_tokens.intersection(
            termos_documentais
        )

        if termos_query:
            ocorrencias_documentais = sum(
                1
                for termo in termos_query
                if termo in texto_tokens
            )

            score += ocorrencias_documentais * 1.5

            # A NT-02 é a fonte principal para requisitos
            # documentais.
            if "nota_tecnica_02_documentos.pdf" in texto_norm:
                score += 2.5

            # Campos C1-C7 são especialmente relevantes para
            # perguntas sobre os requisitos do documento fiscal.
            campos_documentais = {
                "c1",
                "c2",
                "c3",
                "c4",
                "c5",
                "c6",
                "c7",
            }

            if texto_tokens.intersection(campos_documentais):
                score += 2.0

        return score
        query_norm = self._normalize(query)
        texto_norm = self._normalize(texto)

        score = 0.0

        # 1. Frase completa aparece no chunk
        if query_norm and query_norm in texto_norm:
            score += 5.0

        query_tokens = self._tokens(query)
        texto_tokens = self._tokens(texto)

        if query_tokens:
            overlap = len(
                query_tokens.intersection(texto_tokens)
            ) / len(query_tokens)

            score += overlap * 2.0

        # 2. Identificadores numéricos exatos:
        # TUSS, número de artigo, circular etc.
        numeros_query = re.findall(
            r"\b\d{4,}\b",
            query,
        )

        for numero in numeros_query:
            if numero in texto:
                score += 8.0

        # 3. Referências normativas curtas.
        referencias = re.findall(
            r"\b(?:art\.?|artigo|tuss|nt)[\s\-]*\d+\b",
            query_norm,
        )

        for referencia in referencias:
            if referencia in texto_norm:
                score += 4.0

        return score

    def rerank(
        self,
        query: str,
            nodes: list[NodeWithScore],
    ) -> list[NodeWithScore]:

        avaliados: list[NodeWithScore] = []

        for node in nodes:
            texto = node.node.get_content()

            score_fusion = float(
                node.score or 0.0
            )

            score_extra = self._score_extra(
                query,
                texto,
            )

            score_final = (
                score_fusion
                + score_extra
            )

            avaliados.append(
                NodeWithScore(
                    node=node.node,
                    score=score_final,
                )
            )

        avaliados.sort(
            key=lambda item: float(
                item.score or 0.0
            ),
            reverse=True,
        )

        return avaliados[:self.top_n]