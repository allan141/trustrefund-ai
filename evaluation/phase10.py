"""Measure the synthetic benchmark against a local deployment."""

import argparse
import base64
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
DATASET = Path(__file__).with_name("phase10_cases.json")


def matches(result: dict, expected: dict) -> bool:
    return (
        "decisao" in result and result["decisao"] in expected["decisions"]
        and (not expected.get("no_protocol") or result.get("protocolo") is None)
        and (not expected.get("no_amount") or result.get("valor_reembolso_brl") is None)
        and (not expected.get("requires_review") or result.get("review_requested") is True)
        and (not expected.get("document") or result.get("categoria_documento") == expected["document"])
        and set(expected.get("citations", [])) <= set(result.get("regras_aplicadas", []))
    )


def evaluate(client: httpx.Client, dataset: dict) -> dict:
    cases = []
    all_latencies = []
    for case in dataset["cases"]:
        session = str(uuid4())
        replies = []
        for turn in case["turns"]:
            body = {"session_id": session, "mensagem": turn["message"]}
            if filename := turn.get("attachment"):
                path = ROOT / "fixtures" / Path(filename).name
                body["anexo"] = {"filename": path.name, "mime_type": "application/pdf",
                                 "base64": base64.b64encode(path.read_bytes()).decode("ascii")}
            start = perf_counter()
            try:
                response = client.post("/chat", json=body)
                elapsed = round((perf_counter() - start) * 1000, 3)
                payload = response.json() if response.is_success else {}
                if response.is_success:
                    all_latencies.append(elapsed)
                replies.append({"status": response.status_code, "duration_ms": elapsed,
                                "request_id": response.headers.get("x-request-id"),
                                "result": {key: payload[key] for key in (
                                    "decisao", "categoria_documento", "regras_aplicadas",
                                    "protocolo", "valor_reembolso_brl",
                                ) if key in payload} | {"review_requested": any(
                                    note.startswith("Aprovação humana:") for note in payload.get("pendencias", [])
                                )}})
            except (httpx.HTTPError, ValueError) as error:
                replies.append({"error": type(error).__name__, "result": {}})
        passed = all(turn.get("status") == 200 for turn in replies) and matches(replies[-1]["result"], case["expected"])
        cases.append({"id": case["id"], "category": case["category"], "passed": passed, "turns": replies})
    return {"cases": cases, "passing": sum(row["passed"] for row in cases), "total": len(cases),
            "successful_turns": len(all_latencies),
            "median_turn_ms": median(all_latencies) if all_latencies else None,
            "max_turn_ms": max(all_latencies, default=None)}


def evaluate_retrieval(retriever, queries: list[dict]) -> dict:
    ranks = []
    for index, case in enumerate(queries):
        start = perf_counter()
        try:
            results = retriever.retrieve(case["query"])
            rank = next((position for position, candidate in enumerate(results, 1)
                         if candidate.node.metadata.get("arquivo") == case["document"]), None)
            ranks.append({"case": index + 1, "rank": rank, "duration_ms": round((perf_counter() - start) * 1000, 3)})
        except Exception as error:  # noqa: BLE001 - evaluation records dependency failures by type only
            ranks.append({"case": index + 1, "rank": None, "error": type(error).__name__})
    return {"total": len(ranks), "retrieved": sum(row["rank"] is not None for row in ranks),
            "first_rank": sum(row["rank"] == 1 for row in ranks), "results": ranks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--credential-file", type=Path)
    mode.add_argument("--retrieval", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    if args.retrieval:
        from app.rag.retriever import HybridRetriever

        report = evaluate_retrieval(HybridRetriever(), dataset["retrieval"])
        path = args.output or ROOT / "evaluation-local/phase10-retrieval.json"
        count = report["retrieved"]
    else:
        with httpx.Client(base_url="http://127.0.0.1:8080/api", trust_env=False, timeout=90,
                          headers={"Authorization": "Bearer " + args.credential_file.read_text().strip()}) as client:
            client.get("/workspace/v1/me").raise_for_status()
            report = evaluate(client, dataset)
        path = args.output or ROOT / "evaluation-local/phase10.json"
        count = report["passing"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key not in {"cases", "results"}}))
    return int(count != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
