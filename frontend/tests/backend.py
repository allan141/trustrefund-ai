"""Deterministic synthetic graph fixture behind the real workspace API and RBAC."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        os.environ.update({
            "GEMINI_API_KEY": "e2e-fixture-placeholder",
            "TRUSTREFUND_SECURITY_DB": str(root / "access.sqlite3"),
            "TRUSTREFUND_AUDIT_DIRECTORY": str(root / "audit"),
            "TRUSTREFUND_PAYMENTS_MODE": "simulation",
            "TRUSTREFUND_PAYMENTS_DB": str(root / "quotes.sqlite3"),
        })
        from app.security import AccessStore, current_principal

        access = AccessStore(root / "access.sqlite3")
        credentials = {}
        for tenant, subject, role, scopes in (
            ("demo", "operator", "operator", {"chat:run", "claims:read"}),
            ("demo", "analyst", "analyst", {"protocol:approve", "audit:read"}),
            ("other", "outsider", "operator", {"chat:run", "claims:read"}),
            ("demo", "consumer", "consumer", {"commerce:consume"}),
            ("demo", "reviewer", "commerce_approver", {"commerce:approve"}),
        ):
            _, credentials[subject] = access.issue(tenant, subject, role, scopes, 900)

        async def fixture(state, *, config):
            principal = current_principal.get()
            assert principal is not None and config["configurable"]["thread_id"]
            if "review" in state["mensagem_atual"].lower():
                approval_id = access.request_approval(principal, "a" * 64)
                return {"resposta_turno": "Synthetic fixture: independent review required.",
                        "decisao": "ESCALADO_ANALISTA", "regras_aplicadas": ["ART-43"],
                        "pendencias": [f"Aprovação humana: {approval_id}"]}
            return {"resposta_turno": "Synthetic fixture: eligibility check completed.", "decisao": "APROVADO",
                    "categoria_documento": "CONSULTA_MEDICA", "regras_aplicadas": ["ART-43"]}

        signals = ROOT / "frontend-local"
        signals.mkdir(parents=True, exist_ok=True, mode=0o700)
        output = signals / "e2e-credentials.json"
        output.write_text(json.dumps(credentials), encoding="utf-8")
        try:
            graph_module = ModuleType("app.agents.supervisor.graph")
            graph_module.graph = SimpleNamespace(ainvoke=fixture)
            graph_module.checkpointer = SimpleNamespace()
            graph_module.configure_checkpointer = lambda checkpointer: (graph_module.graph, checkpointer)
            with patch.dict(sys.modules, {graph_module.__name__: graph_module}):
                from app.main import app
                uvicorn.run(app, host="127.0.0.1", port=8002, access_log=False)
        finally:
            output.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
