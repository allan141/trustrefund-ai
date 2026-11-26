from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas import DocumentCategory


class ExtractedDocument(BaseModel):
    categoria: DocumentCategory

    valor_pago: str | None = None
    data_atendimento: str | None = None
    data_emissao: str | None = None

    codigo_procedimento: str | None = None

    finalidade: str | None = None

    nome_paciente: str | None = None
    nome_prestador: str | None = None
    registro_conselho: str | None = None

    numero_sessao: int | None = None

    campos_encontrados: list[str] = Field(
        default_factory=list
    )