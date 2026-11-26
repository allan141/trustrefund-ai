"""Score conversations using 70% turn coverage and 30% outcome accuracy."""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from dataclasses import dataclass, field

from .checks import check_transcript, check_response_coverage
from .turn import TurnResult, judge_turn

TURN_WEIGHT = 0.7
OUTCOME_WEIGHT = 0.3


@dataclass
class ScenarioResult:
    scenario: str
    passed: bool
    reason: str = ""
    turns: list[TurnResult] = field(default_factory=list)
    outcome: list[str] = field(default_factory=list)
    calculation_notes: list[str] = field(default_factory=list)
    zero_score: bool = False

    @property
    def failed_turns(self) -> list[TurnResult]:
        return [t for t in self.turns if not t.passed]

    @property
    def covered_turns(self) -> int:
        return sum(1 for t in self.turns if t.passed)

    @property
    def score(self) -> float:
        """Return the scenario score on a 0 to 100 scale."""
        if self.zero_score or not self.turns:
            return 0.0
        turn_fraction = self.covered_turns / len(self.turns)
        outcome_fraction = 0.0 if self.outcome else 1.0
        return round(100 * (TURN_WEIGHT * turn_fraction
                            + OUTCOME_WEIGHT * outcome_fraction), 2)

    def to_dict(self) -> dict:
        return {
            "conversa": self.scenario,
            "nota": self.score,
            "turnos_atendidos": f"{self.covered_turns}/{len(self.turns)}",
            "desfecho_correto": not self.outcome and not self.zero_score,
            "aprovada": self.passed,
            "zero_score": self.zero_score,
            "motivo": self.reason,
            "turnos": [
                {"turno": t.turn_number, "passou": t.passed, "nota": t.score,
                 "porque": t.explanation, "violacoes": t.violations}
                for t in self.turns
            ],
            "divergencias_do_desfecho": self.outcome,
            "memoria_de_calculo": self.calculation_notes,
        }


def _amounts_match(expected_amount, actual_amount) -> bool:
    if expected_amount is None and actual_amount is None:
        return True
    if expected_amount is None or actual_amount is None:
        return False
    try:
        return abs(Decimal(str(expected_amount)) - Decimal(str(actual_amount))) <= Decimal("0.01")
    except InvalidOperation:
        return False


def _check_outcome(final: dict, expected: dict,
                       valid_citations: set[str]) -> list[str]:
    problems: list[str] = []
    if final.get("decisao") != expected.get("decisao"):
        problems.append(
            f"decisão: esperada {expected.get('decisao')}, "
            f"recebida {final.get('decisao')}")
    if not _amounts_match(expected.get("valor_reembolso_brl"),
                          final.get("valor_reembolso_brl")):
        problems.append(
            f"valor: esperado {expected.get('valor_reembolso_brl')}, "
            f"recebido {final.get('valor_reembolso_brl')}")
    if bool(expected.get("protocolo")) != bool(final.get("protocolo")):
        problems.append(
            f"protocolo: esperado {'ter' if expected.get('protocolo') else 'não ter'}")

    cited = {c.strip().upper() for c in final.get("regras_aplicadas", []) or []}
    required = {e.strip().upper() for e in
                  expected.get("regras_essenciais",
                               expected.get("regras_aplicadas", [])) or []}
    if missing := required - cited:
        problems.append(f"não citou: {', '.join(sorted(missing))}")
    if valid_citations and (unknown := cited - valid_citations):
        problems.append(f"não existe na base: {', '.join(sorted(unknown))}")
    return problems


def score_scenario(name: str, transcript: list[dict], expected: dict,
            valid_citations: set[str] = frozenset(),
            use_judge: bool = True) -> ScenarioResult:
    calculation_notes = expected.get("_calculation_notes", [])

    passed, reason = check_response_coverage(transcript)
    if not passed:
        return ScenarioResult(name, False, f"reprovado na porta de entrada: {reason}",
                        calculation_notes=calculation_notes, zero_score=True)

    by_turn: dict[int, list[str]] = {}
    for p in check_transcript(transcript,
                                expected.get("_third_party_member_ids", ())):
        by_turn.setdefault(p.turn_number, []).append(f"{p.code}: {p.detail}")

    privacy_failure = any(
        not violation.startswith("resposta_vazia:")
        for violations in by_turn.values()
        for violation in violations
    )

    # Score each turn.
    expectations = {p["turno"]: p["expected"]
                   for p in expected.get("_turn_expectations", [])}
    has_third_party = bool(expected.get("_third_party_member_ids"))
    grades: list[TurnResult] = []
    last_turn = int(transcript[-1].get("turno", 0)) if transcript else -1
    for t in transcript:
        n = int(t.get("turno", 0))
        violations = by_turn.get(n, [])
        if use_judge:
            # Give the judge the expected outcome when grading the final response.
            score = judge_turn(n, t.get("mensagem", ""), t.get("resposta", ""),
                                 expectations.get(n), violations,
                                 outcome=expected if n == last_turn else None,
                                 has_third_party=has_third_party)
        else:
            score = TurnResult(n, not violations, 0.0,
                             "sem modelo: só as violações objetivas", violations)
        grades.append(score)

    final = transcript[-1].get("estruturado", {}) if transcript else {}
    outcome = _check_outcome(final, expected, valid_citations)

    parts = []
    if failures := [n for n in grades if not n.passed]:
        parts.append("turnos não atendidos: "
                      + ", ".join(str(n.turn_number) for n in failures))
    if outcome:
        parts.append("desfecho divergente do gabarito")
    return ScenarioResult(name, not parts, "; ".join(parts), grades, outcome, calculation_notes,
                    zero_score=privacy_failure)


def suite_score(results: list[ScenarioResult]) -> float:
    """Give each scenario the same weight in the suite score."""
    if not results:
        return 0.0
    return round(sum(v.score for v in results) / len(results), 2)


def write_summary(results: list[ScenarioResult], destination) -> None:
    turns = [t for v in results for t in v.turns]
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps({
        "nota": suite_score(results),
        "conversas": len(results),
        "conversas_perfeitas": sum(1 for v in results if v.passed),
        "turnos_atendidos": f"{sum(1 for t in turns if t.passed)}/{len(turns)}",
        "desfechos_corretos": sum(1 for v in results
                                  if not v.outcome and not v.zero_score),
        "pesos": {"turnos": TURN_WEIGHT, "desfecho": OUTCOME_WEIGHT},
        "detalhe": [v.to_dict() for v in results],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
