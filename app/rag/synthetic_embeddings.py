"""Deterministic embeddings reserved for isolated, synthetic integration tests."""

from __future__ import annotations

import hashlib
import math
import re

from langchain_core.embeddings import Embeddings


class DeterministicTestEmbeddings(Embeddings):
    """Create stable hash-bucket vectors without contacting an embedding service."""

    def __init__(self, dimensions: int = 1536) -> None:
        if dimensions < 1:
            raise ValueError("Embedding dimensions must be positive.")
        self.dimensions = dimensions

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for token in re.findall(r"\w+", text.casefold()):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            vector[index] += 1.0 if digest[4] & 1 else -1.0
        magnitude = math.sqrt(sum(value * value for value in vector))
        if magnitude:
            vector = [value / magnitude for value in vector]
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)
