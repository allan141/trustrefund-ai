"""Simulate beneficiary messages from scripted intents."""

from __future__ import annotations

from .llm import generate_json

SYSTEM_PROMPT = """Você faz o papel de um beneficiário de plano de saúde falando com o
atendimento pelo chat. Você não trabalha com saúde, não conhece o vocabulário da
operadora e escreve como gente escreve em aplicativo: frases curtas, minúsculas,
sem formalidade, às vezes com um "ah" ou um "então".

Você recebe UMA intenção — o que precisa dizer ou perguntar agora — e o que já
foi conversado. Verbalize essa intenção com as suas palavras, reagindo ao que o
atendente acabou de dizer.

Regras:
- diga só o que a intenção manda; não invente fatos novos sobre o seu caso
- preserve exatamente identificadores, valores e datas presentes na intenção
- não use termos técnicos que um leigo não usaria (nada de "coparticipação",
  "TUSS", "alçada", "protocolo" — a não ser que o atendente tenha usado antes)
- uma ou duas frases, no máximo
- se a intenção for uma pergunta, pergunte de verdade
- não repita palavra por palavra o que você já disse antes

Responda só com JSON: {"mensagem": "..."}"""


def _format_history(transcript: list[dict], limit: int = 6) -> str:
    lines = []
    for t in transcript[-limit:]:
        if msg := (t.get("mensagem") or "").strip():
            lines.append(f"você: {msg}")
        if resp := (t.get("resposta") or "").strip():
            lines.append(f"atendente: {resp}")
    return "\n".join(lines) or "(a conversa ainda não começou)"


def generate_message(intent: str, transcript: list[dict], persona: dict) -> str:
    """Transforma uma intenção do roteiro na fala do beneficiário."""
    user_prompt = f"""Sobre você: {persona.get('nome', 'você')}, beneficiário do plano
{persona.get('plano', '')}. Carteirinha {persona.get('carteirinha', '')}.

Conversa até agora:
{_format_history(transcript)}

A sua intenção neste turno:
{intent}

Escreva a sua mensagem."""
    reply = generate_json(SYSTEM_PROMPT, user_prompt).get("mensagem")
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError("Beneficiary model returned an invalid message.")
    return reply.strip()
