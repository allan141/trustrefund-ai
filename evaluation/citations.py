"""Extract valid citation codes from the active knowledge base."""

from __future__ import annotations

import re
from pathlib import Path

from app.rag.corpus import SOURCE_SUFFIXES

CITATION_PATTERNS = (
    (re.compile(r"\bArt\. (\d+)"), "ART-{}"),
    (re.compile(r"\bCIRCULAR NORMATIVA (\d+)/(\d+)"), "CIRC-{}-{}"),
    (re.compile(r"\b(\d{8})\b"), "TUSS-{}"),
)


def _read_text(path: Path) -> str:
    if path.suffix.lower() == ".txt":
        return path.read_text(encoding="utf-8")
    if path.suffix == ".docx":
        from docx import Document
        return "\n".join(p.text for p in Document(str(path)).paragraphs)
    import pymupdf
    with pymupdf.open(path) as pdf:
        return "\n".join(page.get_text() for page in pdf)


def valid_citations(knowledge_base: Path) -> set[str]:
    """Return citation codes found in supported knowledge documents."""
    citations = {"ANEXO-IV", "NT-02"}
    for file in sorted(Path(knowledge_base).glob("*")):
        if file.suffix.lower() not in SOURCE_SUFFIXES:
            continue
        text = _read_text(file)
        for pattern, template in CITATION_PATTERNS:
            for m in pattern.finditer(text):
                citations.add(template.format(*m.groups()))
    return citations
