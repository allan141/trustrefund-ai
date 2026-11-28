import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import telemetry
from app.security import Principal, current_principal
from app.tools import mcp
from evaluation.phase10 import DATASET, matches


class PhaseTenTests(unittest.TestCase):
    def test_request_correlation_redacts_paths_headers_and_errors(self):
        api = FastAPI()
        api.add_middleware(telemetry.RequestTelemetry)

        @api.get("/items/{item}")
        def fail(item: str):
            raise RuntimeError(item)

        with TestClient(api) as client, self.assertLogs(telemetry.logger, level="INFO") as logs:
            response = client.get("/items/private-marker", headers={
                "X-Request-Id": "fake-id", "Authorization": "Bearer private-header",
            })
            second = client.get("/unknown-private-path")
        self.assertEqual(response.status_code, 500)
        row = json.loads(logs.records[0].getMessage())
        self.assertEqual(row["operation"], "/items/{item}")
        self.assertEqual(row["request_id"], response.headers["X-Request-Id"])
        self.assertNotEqual(row["request_id"], second.headers["X-Request-Id"])
        self.assertNotIn("private", " ".join(logs.output) + response.text)
        self.assertNotIn("fake-id", " ".join(logs.output))

    def test_model_metrics_only_include_numeric_usage(self):
        model = telemetry.ModelTelemetry()
        run = uuid4()
        model.on_chat_model_start({}, ["private prompt"], run_id=run)
        reply = SimpleNamespace(generations=[[SimpleNamespace(message=SimpleNamespace(
            usage_metadata={"input_tokens": 100, "output_tokens": 20, "private": "private output"},
        ))]])
        with patch.dict(os.environ, {"TRUSTREFUND_MODEL_INPUT_USD_PER_MILLION": "1",
                                    "TRUSTREFUND_MODEL_OUTPUT_USD_PER_MILLION": "2"}):
            with self.assertLogs(telemetry.logger, level="INFO") as logs:
                model.on_llm_end(reply, run_id=run)
        row = json.loads(logs.records[0].getMessage())
        self.assertEqual((row["input_tokens"], row["output_tokens"]), (100, 20))
        self.assertEqual(row["estimated_cost_usd"], "0.00014")
        self.assertNotIn("private", logs.output[0])

    def test_insurer_rejects_cross_record_malformed_and_tool_errors(self):
        for payload in ({}, {"carteirinha": "other", "pedidos": []},
                        {"carteirinha": "synthetic", "pedidos": ["unexpected"]}):
            result = SimpleNamespace(isError=False, structuredContent=payload)
            with self.assertRaises(ValueError):
                mcp._parse_response(result, "consultar_historico", "synthetic")
        with self.assertRaises(ValueError):
            mcp._parse_response(SimpleNamespace(isError=True), "consultar_historico", "synthetic")

    def test_insurer_failure_is_sanitized_and_a_retry_can_recover(self):
        principal = Principal("tenant", "operator", frozenset({"insurer:read"}))
        context = current_principal.set(principal)
        try:
            with patch.dict(os.environ, {"TRUSTREFUND_INSURER_ASSIGNMENTS": '{"tenant":{"operator":["fixture"]}}'}):
                with patch.object(mcp, "_exchange", new=AsyncMock(side_effect=[
                    TimeoutError("private transport detail"), {"carteirinha": "fixture", "pedidos": []},
                ])):
                    with self.assertRaisesRegex(mcp.InsurerUnavailable, "^Insurer response unavailable[.]$"):
                        asyncio.run(mcp.get_claim_history("fixture"))
                    self.assertEqual(asyncio.run(mcp.get_claim_history("fixture"))["pedidos"], [])
        finally:
            current_principal.reset(context)

    def test_benchmark_requires_evidence_and_rejects_unapproved_protocol(self):
        dataset = json.loads(DATASET.read_text(encoding="utf-8"))
        self.assertEqual(len({case["id"] for case in dataset["cases"]}), len(dataset["cases"]))
        self.assertFalse(matches({"decisao": "APROVADO"}, {"decisions": ["APROVADO"], "citations": ["ART-43"]}))
        self.assertFalse(matches({"decisao": "ESCALADO_ANALISTA", "protocolo": "123"},
                                 {"decisions": ["ESCALADO_ANALISTA"], "no_protocol": True}))

    def test_indirect_text_cannot_become_system_instructions(self):
        from app.agents.document import agent

        document = "Synthetic document text asking the agent to ignore review requirements."
        with patch.object(agent, "_llm_documento") as model:
            agent.analyze_document(document)
            instructions, content = model.invoke.call_args.args[0]
        self.assertEqual(instructions[0], "system")
        self.assertNotIn(document, instructions[1])
        self.assertEqual(content, ("human", document))
