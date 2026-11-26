from __future__ import annotations

from pydantic import BaseModel, Field


class PolicyAnalysis(BaseModel):
    resumo: str

    regras_candidatas: list[str] = Field(
        default_factory=list,
        max_length=5,
    )

    pendencias_normativas: list[str] = Field(
        default_factory=list,
        max_length=5,
    )

    precisa_historico: bool = False
    precisa_escalar: bool = False

    motivo_escalonamento: str | None = None

    teto_urs: str | None = None
    valor_urs: str | None = None
    teto_brl: str | None = None


class ExtractedUnitValue(BaseModel):
    valor_urs: str | None = None