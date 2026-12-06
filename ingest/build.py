"""Build a new RAG index from a locally approved knowledge corpus."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from docx import Document as DocxDocument
from llama_index.core import Document, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.langchain import LangchainEmbedding

from app.llm import (
    EMBEDDING_DIMENSIONS,
    ModelConfigurationError,
    create_embeddings,
    embedding_provider_name,
    embedding_model_name,
)
from app.rag.corpus import verify_corpus

ROOT = Path(__file__).resolve().parents[1]
CHUNK_SIZE = 700
CHUNK_OVERLAP = 100


def read_document(path: Path) -> str:
    if path.suffix.lower() == ".txt":
        return path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".docx":
        return "\n\n".join(p.text.strip() for p in DocxDocument(path).paragraphs if p.text.strip())
    with pymupdf.open(path) as pdf:
        return "\n\n".join(
            f"[PÁGINA {number}]\n{text}"
            for number, page in enumerate(pdf, start=1)
            if (text := page.get_text().strip())
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge-base", type=Path, default=ROOT / "kb")
    parser.add_argument("--output", type=Path, required=True, help="New directory for the index")
    parser.add_argument("--authorization", type=Path, required=True,
                        help="Local approval record covering the source hashes and provider")
    args = parser.parse_args()
    destination = args.output.resolve()
    if destination.exists():
        parser.error("Output directory already exists. Choose a new directory.")
    recipient = embedding_provider_name()
    approval = verify_corpus(args.knowledge_base, args.authorization, recipient)

    documents = []
    for name, expected_hash in approval["documents"].items():
        path = args.knowledge_base / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
            raise ValueError("Corpus changed during ingestion.")
        text = read_document(path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
            raise ValueError("Corpus changed during ingestion.")
        if not text.strip():
            parser.error(f"No text extracted from {path.name}.")
        documents.append(Document(
            text=text, metadata={"arquivo": path.name, "tipo_arquivo": path.suffix.lower()[1:]},
        ))

    splitter = SentenceSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    nodes = splitter.get_nodes_from_documents(documents)
    embeddings = LangchainEmbedding(create_embeddings())
    index = VectorStoreIndex(nodes, embed_model=embeddings, show_progress=True)
    vectors = index.vector_store.data.embedding_dict.values()
    if len(vectors) != len(nodes) or any(len(vector) != EMBEDDING_DIMENSIONS for vector in vectors):
        raise ValueError("Stored vectors do not match the expected count and dimensions.")

    manifest = {
        "schema_version": 2,
        "documents": approval["documents"],
        "corpus_version": approval["corpus_version"],
        "embedding_provider": recipient,
        "chunk_count": len(nodes),
        "chunk_size": CHUNK_SIZE,
        "chunk_overlap": CHUNK_OVERLAP,
        "embedding_model": embedding_model_name(),
        "embedding_dimensions": EMBEDDING_DIMENSIONS,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".index-", dir=destination.parent) as temp:
        staged = Path(temp) / "index"
        index.storage_context.persist(persist_dir=str(staged))
        (staged / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        staged.rename(destination)
    print(f"Indexed {len(documents)} documents and {len(nodes)} chunks in {destination}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # noqa: BLE001 - command boundary sanitizes provider and parser failures
        message = str(error) if isinstance(error, ModelConfigurationError) else type(error).__name__
        raise SystemExit(f"Index build failed: {message}") from None
