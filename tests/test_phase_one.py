"""Offline contracts for provider reliability and evidence integrity."""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from docx import Document
from langchain_core.embeddings import Embeddings

from app.agents.policy.validator import (
    validate_candidate_rules,
    validate_procedure_code,
)
from app.llm import (
    EMBEDDING_DIMENSIONS,
    GEMINI_ENDPOINT,
    ModelConfigurationError,
    model_settings,
)
from app.rag.corpus import document_hashes
from app.rag.retriever import HybridRetriever
from evaluation.llm import ModelResponseError, generate_json
from ingest.build import main as build_index


class FixtureEmbeddings(Embeddings):
    """A controlled dense ranking for the two synthetic documents."""

    def embed_query(self, text):
        first = "cardiologia" in text.lower() or "coracao" in text.lower()
        return [float(first), float(not first)] + [0.0] * (EMBEDDING_DIMENSIONS - 2)

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


class PhaseOneTests(unittest.TestCase):
    def test_direct_key_cannot_be_sent_to_another_host(self):
        with (
            patch.dict(os.environ, {
                "GEMINI_API_KEY": "synthetic-secret", "GEMINI_BASE_URL": "https://other.invalid",
            }, clear=True),
            self.assertRaisesRegex(ModelConfigurationError, "official Gemini endpoint"),
        ):
            model_settings()

    def test_evaluator_retries_transient_response_and_honors_delay(self):
        statuses = iter((429, 503, 200))

        def respond(request):
            self.assertEqual(request.url.host, "generativelanguage.googleapis.com")
            self.assertEqual(request.headers["x-goog-api-key"], "synthetic-secret")
            status = next(statuses)
            return httpx.Response(
                status, headers={"Retry-After": "3"} if status == 429 else {},
                json={"candidates": [{"content": {"parts": [{"text": "{\"ok\": true}"}]}}]},
            )

        client = httpx.Client(transport=httpx.MockTransport(respond))
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-secret"}, clear=True), \
             patch("evaluation.llm.httpx.Client", return_value=client), \
             patch("evaluation.llm.time.sleep") as sleep:
            self.assertEqual(generate_json("Test", "Synthetic fixture"), {"ok": True})
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [3, 2])

    def test_permanent_failure_is_redacted_without_retry(self):
        def respond(request):
            return httpx.Response(403, text="synthetic-secret")

        client = httpx.Client(transport=httpx.MockTransport(respond))
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-secret"}, clear=True), \
             patch("evaluation.llm.httpx.Client", return_value=client), \
             patch("evaluation.llm.time.sleep") as sleep:
            with self.assertRaisesRegex(ModelResponseError, r"^Gemini returned HTTP 403\.$"):
                generate_json("Test", "Synthetic fixture")
            sleep.assert_not_called()

    def test_index_build_retrieval_and_authorized_corpus_integrity(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            corpus = root / "corpus"
            corpus.mkdir()
            index = root / "index"
            for name, text in (
                ("heart", "Art. 14. Cardiologia tem cobertura para o procedimento 12345678."),
                ("vision", "Art. 25. Oftalmologia exige autorização para o procedimento 87654321."),
            ):
                document = Document()
                document.add_paragraph(text)
                document.save(corpus / f"{name}.docx")
            approval = corpus / ".authorization.json"
            record = {
                "recipient": GEMINI_ENDPOINT,
                "corpus_version": "synthetic-test-v1",
                "approval_reference": "Unit test with synthetic text and no external transport",
                "documents": document_hashes(corpus),
            }
            args = ["ingest", "--knowledge-base", str(corpus), "--output", str(index),
                    "--authorization", str(approval)]
            settings = {
                "GEMINI_API_KEY": "synthetic-secret",
                "TRUSTREFUND_RUNTIME_KNOWLEDGE_DIRECTORY": str(corpus),
                "TRUSTREFUND_RUNTIME_INDEX_DIRECTORY": str(index),
            }
            with patch.dict(os.environ, settings, clear=True), patch("sys.argv", args), \
                 patch("ingest.build.create_embeddings", return_value=FixtureEmbeddings()) as embed, \
                 patch("app.rag.retriever.create_embeddings", return_value=FixtureEmbeddings()):
                approval.write_text(json.dumps(record | {"recipient": "https://other.invalid"}))
                with self.assertRaises(ValueError):
                    build_index()
                embed.assert_not_called()
                approval.write_text(json.dumps(record))
                self.assertEqual(build_index(), 0)
                self.assertEqual(json.loads((index / "manifest.json").read_text())["documents"], record["documents"])
                retriever = HybridRetriever(dense_top_k=2, bm25_top_k=2, fusion_top_k=2)
                self.assertEqual(retriever.dense.retrieve("coracao")[0].metadata["arquivo"], "heart.docx")
                self.assertEqual(retriever.bm25.retrieve("cardiologia")[0].metadata["arquivo"], "heart.docx")
                self.assertEqual(retriever.retrieve("cardiologia")[0].metadata["arquivo"], "heart.docx")
                (corpus / "heart.docx").write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    HybridRetriever()

    def test_citations_match_exact_evidence(self):
        evidence = [{"texto": "Art. 14. Cardiologia 12345678. Circular Normativa 02/2026."}]
        self.assertEqual(
            validate_candidate_rules(["ART-1", "ART-14", "CIRC-02-2026", "ART-999"], evidence, "12345678"),
            ["ART-14", "CIRC-02-2026"],
        )
        self.assertIsNone(validate_procedure_code("12345678", [{"texto": "9123456780"}]))


if __name__ == "__main__":
    unittest.main()
