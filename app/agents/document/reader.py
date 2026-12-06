from __future__ import annotations

import base64
import io
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image


def decode_base64(conteudo_base64: str) -> bytes:
    try:
        decoded = base64.b64decode(conteudo_base64, validate=True)
        if len(decoded) > 4 * 1024 * 1024:
            raise ValueError("Attachment exceeds the decoded limit.")
        return decoded
    except Exception as exc:
        raise ValueError("Anexo com base64 inválido") from exc


def extract_pdf_text(dados: bytes) -> str:
    texto_paginas: list[str] = []

    with pymupdf.open(stream=dados, filetype="pdf") as pdf:
        if pdf.needs_pass or len(pdf) > 10:
            raise ValueError("Unsupported PDF page count or encryption.")
        for pagina in pdf:
            texto = pagina.get_text("text").strip()

            # PDF digital
            if texto:
                texto_paginas.append(texto)
                continue

            # PDF escaneado: tenta OCR da página
            if pagina.rect.width * pagina.rect.height * (200 / 72) ** 2 > 16_000_000:
                raise ValueError("PDF rendering exceeds the pixel limit.")
            pix = pagina.get_pixmap(dpi=200)

            imagem = Image.open(
                io.BytesIO(pix.tobytes("png"))
            )

            texto_ocr = pytesseract.image_to_string(
                imagem,
                lang="por",
                timeout=10,
            ).strip()

            if texto_ocr:
                texto_paginas.append(texto_ocr)

    return "\n\n".join(texto_paginas).strip()


def extract_image_text(dados: bytes) -> str:
    with Image.open(io.BytesIO(dados), formats=("PNG", "JPEG", "WEBP")) as imagem:
        if imagem.width * imagem.height > 16_000_000 or getattr(imagem, "n_frames", 1) != 1:
            raise ValueError("Unsupported image dimensions or frame count.")
        texto = pytesseract.image_to_string(imagem, lang="por", timeout=10)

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

    if mime_type == "application/pdf" and extensao == ".pdf" and dados.startswith(b"%PDF-"):
        return extract_pdf_text(dados)

    signatures = {
        ("image/png", ".png"): dados.startswith(b"\x89PNG\r\n\x1a\n"),
        ("image/jpeg", ".jpg"): dados.startswith(b"\xff\xd8\xff"),
        ("image/jpeg", ".jpeg"): dados.startswith(b"\xff\xd8\xff"),
        ("image/webp", ".webp"): dados.startswith(b"RIFF") and dados[8:12] == b"WEBP",
    }
    if signatures.get((mime_type, extensao)):
        return extract_image_text(dados)

    raise ValueError("Unsupported attachment type.")
