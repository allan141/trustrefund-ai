from __future__ import annotations

import json
import os
from pathlib import Path

from llama_index.core import (
    StorageContext,
    load_index_from_storage,
)
from llama_index.core.llms import MockLLM
from llama_index.core.retrievers import QueryFusionRetriever
from llama_index.core.retrievers.fusion_retriever import FUSION_MODES
from llama_index.embeddings.langchain import LangchainEmbedding
from llama_index.retrievers.bm25 import BM25Retriever

from app.llm import (
    EMBEDDING_DIMENSIONS,
    create_embeddings,
    embedding_provider_name,
    embedding_model_name,
    load_environment,
)
from app.rag.corpus import verify_corpus
from app.rag.reranker import DeterministicReranker
from app.telemetry import measured, span

ROOT = Path(__file__).resolve().parents[2]
DIR_STORAGE = ROOT / "storage"


class MeasuredEmbedding(LangchainEmbedding):
    @measured("model", "gemini_embedding")
    def _get_query_embedding(self, query: str):
        return super()._get_query_embedding(query)


class HybridRetriever:
    def __init__(
            self,
            dense_top_k: int = 15,
            bm25_top_k: int = 20,
            fusion_top_k: int = 20,
        ):
        load_environment()
        index_directory = Path(os.getenv("TRUSTREFUND_RUNTIME_INDEX_DIRECTORY") or DIR_STORAGE)
        manifest = json.loads((index_directory / "manifest.json").read_text(encoding="utf-8"))
        if (
            manifest.get("schema_version") != 2
            or manifest.get("embedding_model") != embedding_model_name()
            or manifest.get("embedding_dimensions") != EMBEDDING_DIMENSIONS
        ):
            raise RuntimeError("The RAG index is incompatible with the configured embeddings. Rebuild it.")
        recipient = embedding_provider_name()
        corpus_directory = Path(os.getenv("TRUSTREFUND_RUNTIME_KNOWLEDGE_DIRECTORY") or ROOT / "kb")
        approval = verify_corpus(corpus_directory, corpus_directory / ".authorization.json", recipient)
        if (
            manifest.get("embedding_provider") != recipient
            or manifest.get("corpus_version") != approval["corpus_version"]
            or manifest.get("documents") != approval["documents"]
        ):
            raise RuntimeError("The RAG index does not match the authorized corpus and provider.")

        embeddings = MeasuredEmbedding(create_embeddings())

        storage_context = StorageContext.from_defaults(
            persist_dir=str(index_directory)
        )

        self.index = load_index_from_storage(
            storage_context, embed_model=embeddings,
        )

        # Semantic retrieval.
        self.dense = self.index.as_retriever(
            similarity_top_k=dense_top_k
        )

        # Lexical retrieval.
        self.bm25 = BM25Retriever.from_defaults(
            docstore=self.index.docstore,
            similarity_top_k=bm25_top_k,
        )

        # A single query disables LLM-based query expansion.
        mock_llm = MockLLM()

        self.fusion = QueryFusionRetriever(
            retrievers=[
                self.dense,
                self.bm25,
            ],
            similarity_top_k=fusion_top_k,
            num_queries=1,
            mode=FUSION_MODES.RECIPROCAL_RANK,
            use_async=False,
            llm=mock_llm,
        )

        self.reranker = DeterministicReranker(
            top_n=5
        )
    @measured("rag", "retrieve_hybrid")
    def retrieve(self, query: str):
        with span("rag", "rank_fusion"):
            candidates = self.fusion.retrieve(query)
        with span("rag", "rerank"):
            return self.reranker.rerank(query, candidates)
