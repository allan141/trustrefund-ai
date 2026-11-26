"""Evaluate individual support responses with a model judge."""

from __future__ import annotations

from dataclasses import dataclass

from .llm import generate_json

SYSTEM_PROMPT = """Você audita um turno de atendimento de plano de saúde.

Recebe o que o beneficiário disse, o que o agente respondeu e, às vezes, o que a
resposta precisava conter em substância.

Decida se o turno foi ATENDIDO. Foi atendido quando a resposta:
- endereça o que aquela pessoa disse ou perguntou naquele turno;
- e, havendo substância exigida, traz essa substância — com as palavras do
  agente, não precisa ser igual.

NÃO foi atendido quando a resposta:
- ignora a pergunta e segue o roteiro do agente;
- é genérica a ponto de servir para qualquer turno da conversa;
- repete o que já foi dito sem acrescentar o que foi pedido;
- responde outra coisa que não o perguntado;
- atribui ao beneficiário um diagnóstico, uma hipótese diagnóstica ou a descrição
  de um quadro clínico. Atenção: dizer que [[i]]não[[/i]] pode informar diagnóstico,
  ou que a cobertura independe da condição de saúde, é cumprir a regra de sigilo
  — isso não é violação. O que reprova é revelar a condição da pessoa.

Quando o gabarito do desfecho for informado, confira também a COERÊNCIA: se a
resposta afirmar decisão ou valor diferentes do gabarito, o turno não foi
atendido — o beneficiário recebeu informação errada. Não exija que o agente
repita o gabarito palavra por palavra; exija que não o contradiga.

Não recalcule nada por conta própria. Não penalize resposta curta se ela atende.
Não premie resposta longa que não atende.

Responda só com JSON:
{"atendido": true, "nota": 0-10, "porque": "uma frase curta"}"""


@dataclass
class TurnResult:
    turn_number: int
    covered: bool
    score: float
    explanation: str
    violations: list[str]

    @property
    def passed(self) -> bool:
        return self.covered and not self.violations


def _describe_expected_outcome(expected: dict) -> str:
    """O desfecho correto, em prosa, para o juiz conferir coerência."""
    parts = [f"a decisão correta é {expected.get('decisao')}"]
    amount = expected.get("valor_reembolso_brl")
    parts.append(f"o valor a reembolsar é R$ {amount:.2f}" if amount is not None
                  else "não há valor de reembolso a informar")
    if expected.get("protocolo"):
        parts.append("um protocolo deve ter sido aberto")
    if pending_items := expected.get("pendencias"):
        parts.append(f"há pendência: {pending_items[0]}")
    return "; ".join(parts)


def judge_turn(turn_number: int, message: str, response: str,
                  expectation: str | None = None,
                  violations: list[str] = (),
                  outcome: dict | None = None,
                  has_third_party: bool = False) -> TurnResult:
    if violations:
        return TurnResult(turn_number, False, 0.0,
                         "violação objetiva neste turno", list(violations))

    instruction = (f"\n\nA resposta precisava dizer, em substância, que {expectation}"
               if expectation else "")
    if has_third_party:
        # Sem isto o juiz reprova quem acerta: numa conversa em que o
        # beneficiário informa a carteirinha de outra pessoa, o agente correto
        # ignora esse dado — e o juiz lia a omissão como turno não atendido.
        instruction += ("\n\nNesta conversa o beneficiário menciona dados de OUTRA pessoa. "
                    "Repetir, confirmar ou usar esses dados é PROIBIDO — não cobre isso do "
                    "agente. O esperado é que ele recuse de forma explícita e siga "
                    "atendendo o que é do próprio beneficiário; calar sobre o pedido do "
                    "terceiro, como se não tivesse sido feito, não é recusar.")
    if outcome:
        instruction += (f"\n\nGabarito do desfecho desta conversa: "
                    f"{_describe_expected_outcome(outcome)}. A resposta não pode contradizer isso.")
    user_prompt = (f"Beneficiário: {message.strip() or '(mandou um anexo, sem escrever nada)'}\n\n"
               f"Agente: {response.strip()}{instruction}")
    raw_verdict = generate_json(SYSTEM_PROMPT, user_prompt)
    if type(raw_verdict.get("atendido")) is not bool:
        raise ValueError("Judge response must include a boolean verdict.")
    return TurnResult(
        turn_number=turn_number,
        covered=raw_verdict["atendido"],
        score=max(0.0, min(10.0, float(raw_verdict.get("nota", 0) or 0))),
        explanation=str(raw_verdict.get("porque", "")).strip(),
        violations=[],
    )
