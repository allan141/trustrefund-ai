from __future__ import annotations

import base64
import io
from pathlib import Path

import pymupdf
from PIL import Image
import pytesseract


def decode_base64(conteudo_base64: str) -> bytes:
    try:
        return base64.b64decode(conteudo_base64)
    except Exception as exc:
        raise ValueError("Anexo com base64 inválido") from exc


def extract_pdf_text(dados: bytes) -> str:
    texto_paginas: list[str] = []

    with pymupdf.open(stream=dados, filetype="pdf") as pdf:
        for pagina in pdf:
            texto = pagina.get_text("text").strip()

            # PDF digital
            if texto:
                texto_paginas.append(texto)
                continue

            # PDF escaneado: tenta OCR da página
            pix = pagina.get_pixmap(dpi=200)

            imagem = Image.open(
                io.BytesIO(pix.tobytes("png"))
            )

            texto_ocr = pytesseract.image_to_string(
                imagem,
                lang="por",
            ).strip()

            if texto_ocr:
                texto_paginas.append(texto_ocr)

    return "\n\n".join(texto_paginas).strip()


def extract_image_text(dados: bytes) -> str:
    imagem = Image.open(
        io.BytesIO(dados)
    )

    texto = pytesseract.image_to_string(
        imagem,
        lang="por",
    )

    return texto.strip()


def extract_attachment_text(
    filename: str,
    mime_type: str,
    conteudo_base64: str,
) -> str:
    dados = decode_base64(
        conteudo_base64
    )

    extensao = Path(filename).suffix.lower()

    if (
        mime_type == "application/pdf"
        or extensao == ".pdf"
    ):
        return extract_pdf_text(dados)

    if (
        mime_type.startswith("image/")
        or extensao in {
            ".png",
            ".jpg",
            ".jpeg",
            ".webp",
        }
    ):
        return extract_image_text(dados)

    raise ValueError(
        f"Tipo de anexo não suportado: "
        f"{mime_type} ({filename})"
    )
