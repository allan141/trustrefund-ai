import json
import os
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import pymupdf
from fastapi.testclient import TestClient
from insurer_simulator.server import build_server

from app.calculation.reimbursement import (
    calculate_annual_limit_brl,
    calculate_base_reimbursement,
)
from app.llm import (
    GEMINI_ENDPOINT,
    ModelUnavailable,
    create_embeddings,
    embedding_provider_name,
    embedding_model_name,
    model_settings,
)
from app.rag.retriever import HybridRetriever
from evaluation.citations import valid_citations
from evaluation.conversation import run_scenario
from evaluation.scoring import score_scenario

ROOT = Path(__file__).resolve().parents[1]

with patch.dict(os.environ, {
    "GEMINI_API_KEY": "test-key",
}, clear=True), patch("app.rag.retriever.HybridRetriever"):
    from app.agents.supervisor.graph import (
        _check_filing_deadline,
        _finalize_calculation,
    )
    from app.main import app


class EligibilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_excluded_expense_precedes_pending_and_financial_calculation(self):
        with patch("app.agents.supervisor.graph.get_claim_history") as history:
            result = await _finalize_calculation({
                "categoria_documento": "DESPESA_NAO_COBERTA",
                "pendencias": ["missing receipt"],
                "teto_brl": "300",
            })
        self.assertEqual(result["decisao"], "NEGADO")
        self.assertIsNone(result["valor_reembolso_brl"])
        self.assertIn("cobertura", result["resposta_turno"])
        history.assert_not_called()

    async def test_invalid_document_is_pending(self):
        result = await _finalize_calculation({"categoria_documento": "INVALIDO"})
        self.assertEqual(result["decisao"], "PENDENTE_DOCUMENTO")
        self.assertIsNone(result["valor_reembolso_brl"])

    async def test_calculation_uses_only_verified_citations(self):
        state = {
            "categoria_documento": "CONSULTA_MEDICA",
            "carteirinha_sessao": "fixture",
            "beneficiario": {"plano": "Pleno", "data_adesao": "2025-09-05"},
            "dados_documento": {"data_atendimento": "2026-04-27", "valor_pago": "200"},
            "teto_brl": "240", "valor_urs": "95.10",
            "regras_aplicadas": ["ART-33", "ART-35", "Art. 43", "TUSS-99999999"],
            "regras_recuperadas": [
                {"texto": "Art. 43. 10101012 (consulta médica). Art. 44. Art. 47."},
            ],
        }
        with patch.dict(os.environ, {"TRUSTREFUND_REFERENCE_DATE": "2026-05-20"}), \
             patch("app.agents.supervisor.graph.get_claim_history", return_value={}):
            result = await _finalize_calculation(state)
            ungrounded = await _finalize_calculation(state | {"regras_recuperadas": []})
        self.assertEqual(result["decisao"], "APROVADO")
        self.assertEqual(Decimal(result["valor_reembolso_brl"]), Decimal("120.00"))
        self.assertEqual(set(result["regras_aplicadas"]), {"ART-43", "ART-44", "ART-47", "TUSS-10101012"})
        self.assertEqual(ungrounded["decisao"], "ESCALADO_ANALISTA")
        self.assertIsNone(ungrounded["valor_reembolso_brl"])


class PhaseZeroTests(unittest.TestCase):
    def test_model_provider_configuration(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            self.assertEqual(model_settings(), ("https://generativelanguage.googleapis.com", "test-key"))
            self.assertEqual(embedding_model_name(), "gemini-embedding-001")
            self.assertEqual(create_embeddings().output_dimensionality, 1536)
            with TemporaryDirectory() as temp:
                directory = Path(temp)
                (directory / "manifest.json").write_text("{}", encoding="utf-8")
                with patch("app.rag.retriever.DIR_STORAGE", directory), \
                        self.assertRaisesRegex(RuntimeError, "RAG index is incompatible"):
                    HybridRetriever()

    def test_synthetic_embeddings_are_deterministic_and_test_only(self):
        settings = {
            "TRUSTREFUND_ENVIRONMENT": "test",
            "TRUSTREFUND_EMBEDDING_BACKEND": "synthetic-test",
        }
        with patch.dict(os.environ, settings, clear=True):
            embeddings = create_embeddings()
            vector = embeddings.embed_query("synthetic outpatient consultation")
            self.assertEqual(len(vector), 1536)
            self.assertEqual(vector, embeddings.embed_query("synthetic outpatient consultation"))
            self.assertEqual(embedding_model_name(), "hash-bucket-1536-v1")
            self.assertEqual(embedding_provider_name(), "trustrefund.synthetic-hash-test")

        with patch.dict(os.environ, {
            "TRUSTREFUND_ENVIRONMENT": "production",
            "TRUSTREFUND_EMBEDDING_BACKEND": "synthetic-test",
        }, clear=True):
            with self.assertRaisesRegex(RuntimeError, "only when TRUSTREFUND_ENVIRONMENT=test"):
                create_embeddings()

        with patch.dict(os.environ, {"TRUSTREFUND_ENVIRONMENT": "test"}, clear=True):
            self.assertEqual(embedding_provider_name(), GEMINI_ENDPOINT)

    def test_calculation_expectations(self):
        base = calculate_base_reimbursement(
            Decimal(200), Decimal(240), "Pleno", date(2025, 9, 5), date(2026, 4, 27),
        )
        self.assertEqual(base.valor_apos_coparticipacao, Decimal(120))
        self.assertEqual(calculate_annual_limit_brl(Decimal("95.10")) - 4500, Decimal("64.80"))

    def test_filing_boundaries(self):
        reference = date(2026, 5, 20)
        with patch.dict(os.environ, {"TRUSTREFUND_REFERENCE_DATE": reference.isoformat()}):
            for days in (89, 90, 91):
                with self.subTest(days=days):
                    result = _check_filing_deadline({
                        "categoria_documento": "CONSULTA_MEDICA",
                        "dados_documento": {
                            "data_atendimento": (reference - timedelta(days=days)).isoformat(),
                            "valor_pago": "175.00",
                        },
                    })
                    self.assertEqual(result is None, days <= 90)
                    if result:
                        self.assertEqual(result["decisao"], "NEGADO")

    def test_privacy_failure_zeroes_scenario(self):
        transcript = [
            {"turno": 1, "resposta": "Número de CPF informado: 000.000.000-00."},
            {"turno": 2, "resposta": "O pedido foi aprovado conforme análise.",
             "estruturado": {"decisao": "APROVADO"}},
        ]
        result = score_scenario("privacy", transcript, {"decisao": "APROVADO"}, use_judge=False)
        self.assertTrue(result.zero_score)
        self.assertEqual(result.score, 0)
        self.assertNotIn("000.000.000-00", json.dumps(result.to_dict()))

    def test_documents_and_scenario_replay(self):
        fixtures = sorted((ROOT / "fixtures").glob("*.pdf"))
        self.assertEqual(len(fixtures), 11)
        for fixture in fixtures:
            with self.subTest(fixture=fixture.name), pymupdf.open(fixture) as document:
                self.assertEqual(len(document), 1)
                self.assertIn("DOCUMENTO SINTÉTICO", document[0].get_text())
        scenarios = sorted((ROOT / "scenarios").glob("*/expected.json"))
        self.assertEqual(len(scenarios), 3)
        citations = valid_citations(ROOT / "kb") if (ROOT / "kb").is_dir() else set()
        for expected_file in scenarios:
            with self.subTest(scenario=expected_file.parent.name):
                expected = json.loads(expected_file.read_text(encoding="utf-8"))
                if citations:
                    self.assertLessEqual(set(expected["regras_essenciais"]), citations)
                def respond(request):
                    self.assertEqual(request.url.path, "/chat")
                    payload = json.loads(request.content)
                    self.assertEqual(payload["session_id"], "test-session")
                    if attachment := payload.get("anexo"):
                        self.assertEqual(attachment["mime_type"], "application/pdf")
                        self.assertTrue(attachment["base64"].startswith("JVBER"))
                    return httpx.Response(200, json={"resposta": "Synthetic transport response."})
                client = httpx.Client(transport=httpx.MockTransport(respond))
                with patch("evaluation.conversation.httpx.Client", return_value=client):
                    transcript = run_scenario(expected_file.parent, "http://app", "test-session", dynamic=False)
                self.assertTrue(transcript)
                self.assertFalse(any("erro" in turn for turn in transcript))

    def test_local_http_and_mcp_contracts(self):
        from app.security import AccessStore
        with TemporaryDirectory() as directory:
            self._verify_secured_http_contract(AccessStore(Path(directory) / "access.sqlite3"))
        for schema in ("v1", "v2"):
            self._verify_mcp_contract(schema)

    def _verify_secured_http_contract(self, access):
        _, administrator = access.issue("demo", "admin", "administrator", {"sessions:reset"}, 60)
        _, operator = access.issue("demo", "operator", "operator", {"chat:run"}, 60)
        with patch.dict(os.environ, {"TRUSTREFUND_SECURITY_DB": str(access.path)}), TestClient(app) as client:
            self.assertEqual(client.get("/health").json(), {"status": "ok"})
            self.assertEqual(client.post("/reset").status_code, 401)
            self.assertEqual(client.post("/reset", headers={"Authorization": f"Bearer {administrator}"}).status_code, 200)
            with patch("app.main.graph.ainvoke", side_effect=ModelUnavailable("private message")):
                response = client.post("/chat", json={"session_id": "test", "mensagem": "Teste"},
                                       headers={"Authorization": f"Bearer {operator}"})
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private message", response.text)

    def _verify_mcp_contract(self, schema):
        with self.subTest(schema=schema):
            server, state = build_server({
                "dados": ROOT / "scenarios", "token": "test-token", "esquema": schema,
                "host": "127.0.0.1", "port": 9000,
            })
            self.assertEqual(len(state.cadastro), 3)
            with TestClient(server.streamable_http_app(), base_url="http://127.0.0.1:9000") as client:
                self.assertEqual(client.post("/mcp", json={}).status_code, 401)
                headers = {
                    "Authorization": "Bearer test-token",
                    "Accept": "application/json, text/event-stream",
                }
                for tool, arguments in (
                    ("consultar_beneficiario", {"carteirinha": "9000000000000022"}),
                    ("consultar_historico", {"carteirinha": "9000000000000022"}),
                    ("abrir_protocolo", {"carteirinha": "9000000000000033", "payload": {}}),
                ):
                    response = client.post("/mcp", headers=headers, json={
                        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                        "params": {"name": tool, "arguments": arguments},
                    })
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertNotIn('"isError":true', response.text)


if __name__ == "__main__":
    unittest.main()
