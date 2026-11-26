"""Verify an explicit, versioned authorization for this corpus and recipient."""

import hashlib
import json
from pathlib import Path

SOURCE_SUFFIXES = {".pdf", ".docx", ".txt"}


def document_hashes(directory: Path) -> dict[str, str]:
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.iterdir())
        if path.is_file() and path.suffix.lower() in SOURCE_SUFFIXES
    }


def verify_corpus(directory: Path, record_path: Path, recipient: str) -> dict:
    record = json.loads(record_path.read_text(encoding="utf-8"))
    hashes = document_hashes(directory)
    if (
        not hashes or record.get("documents") != hashes
        or record.get("recipient") != recipient
        or not (record.get("corpus_version") or "").strip()
        or not (record.get("approval_reference") or "").strip()
    ):
        raise ValueError("Corpus approval must cover every source hash and the configured recipient.")
    return record
