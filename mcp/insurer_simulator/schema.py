"""Serialize eligibility records using the configured schema version."""

from __future__ import annotations

from typing import Literal

from .registry import Beneficiary

SchemaVersion = Literal["v1", "v2"]


def sessoes(b: Beneficiary, versao: SchemaVersion) -> dict:
    if versao == "v1":
        return {"sessoes_terapia_ano": b.sessoes_terapia_ano}
    return {
        "sessoes_terapia": {
            "ano_corrente": b.sessoes_terapia_ano,
            "acumulado": b.acumulado_terapia,
        }
    }


def beneficiario(b: Beneficiary, versao: SchemaVersion) -> dict:
    return {**b.public_record(), **sessoes(b, versao)}
