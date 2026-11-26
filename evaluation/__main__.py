"""Run the synthetic conversation suite and write a machine-readable report."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from statistics import median
from uuid import uuid4

from app.llm import load_environment, model_settings

from .citations import valid_citations
from .conversation import run_scenario, wait_for_health
from .scoring import score_scenario, suite_score

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    load_environment()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--knowledge-base", type=Path,
                        default=Path(os.getenv("TRUSTREFUND_KNOWLEDGE_DIRECTORY") or ROOT / "kb"))
    parser.add_argument("--scenario", help="Scenario directory name")
    parser.add_argument("--scripted", action="store_true", help="Use literal beneficiary messages")
    parser.add_argument("--objective-only", action="store_true", help="Skip model judgment")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show failed turn and outcome checks")
    parser.add_argument("--threshold", type=float, default=70)
    parser.add_argument("--output", type=Path, default=Path("evaluation-results.json"))
    args = parser.parse_args()
    if not 0 <= args.threshold <= 100:
        parser.error("--threshold must be between 0 and 100")
    if args.objective_only and not args.scripted:
        parser.error("--objective-only requires --scripted")

    scenarios = sorted((ROOT / "scenarios").glob("*/expected.json"))
    scenarios = [path for path in scenarios if not args.scenario or path.parent.name == args.scenario]
    if not scenarios:
        parser.error("No matching scenarios")
    try:
        if not args.objective_only:
            model_settings()
        wait_for_health(args.url.rstrip("/"), seconds=20)
        citations = valid_citations(args.knowledge_base)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Evaluation could not start: {error}")
        return 2

    results = []
    errors = []
    latencies = []
    for expected_file in scenarios:
        scenario = expected_file.parent
        try:
            expected = json.loads(expected_file.read_text(encoding="utf-8"))
            transcript = run_scenario(
                scenario, args.url.rstrip("/"), session_id=f"evaluation-{uuid4().hex}",
                dynamic=not args.scripted,
            )
            latencies.extend(
                turn["chat_latency_seconds"] for turn in transcript
                if "chat_latency_seconds" in turn and "erro" not in turn
            )
            failed_turns = [turn["turno"] for turn in transcript if turn.get("erro")]
            if failed_turns:
                raise RuntimeError(f"HTTP or response errors at turns {failed_turns}")
            verdict = score_scenario(
                scenario.name, transcript, expected, citations, use_judge=not args.objective_only,
            )
            results.append(verdict)
            print(f"{scenario.name}: {verdict.score:.2f}")
            if args.verbose and verdict.reason:
                print(f"  {verdict.reason}")
                for turn in verdict.failed_turns:
                    print(f"  Turn {turn.turn_number}: {turn.explanation}")
                    for violation in turn.violations:
                        print(f"    {violation}")
                for problem in verdict.outcome:
                    print(f"  Outcome: {problem}")
        except (KeyError, OSError, TypeError, ValueError, RuntimeError) as error:
            errors.append({"scenario": scenario.name, "error_type": type(error).__name__})
            print(f"{scenario.name}: evaluation error ({type(error).__name__})")

    score = None if errors else suite_score(results)
    report = {
        "mode": "objective_only" if args.objective_only else "model_judge",
        "beneficiary_mode": "scripted" if args.scripted else "model",
        "score": score,
        "turn_quality_assessed": not args.objective_only,
        "threshold": args.threshold,
        "selected_scenarios": len(scenarios),
        "completed_scenarios": len(results),
        "passing_scenarios": sum(result.passed for result in results),
        "chat_latency_seconds": {
            "successful_turns": len(latencies),
            "median": median(latencies) if latencies else None,
            "max": max(latencies, default=None),
        },
        "results": [result.to_dict() for result in results],
        "errors": errors,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if score is None:
        return 2
    return int(score < args.threshold or any(result.zero_score for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
