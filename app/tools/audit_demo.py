"""Create a synthetic audit event and export its unsigned Testnet handoff."""

import argparse
import json
import os
from pathlib import Path
from uuid import UUID

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--operation-id", type=UUID, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    operator = {"Authorization": f"Bearer {os.environ['TRUSTREFUND_OPERATOR_TOKEN']}"}
    reconciler = {"Authorization": f"Bearer {os.environ['TRUSTREFUND_RECONCILER_TOKEN']}"}
    with httpx.Client(base_url=args.base_url, timeout=45) as client:
        created = client.post("/audit/v1/events", json={
            "operation_id": str(args.operation_id), "decision": "NEGADO", "evidence_refs": ["ART-43", "ART-44"],
        }, headers=operator).raise_for_status().json()
        event_id = created["event"]["event_id"]
        handoff = client.get(f"/audit/v1/events/{event_id}/unsigned", headers=reconciler).raise_for_status().json()
    target = Path("audit-local") / f"{event_id}-unsigned.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")
    print(f"Event {event_id}: {created['state']}. Wallet handoff: {target}")


if __name__ == "__main__":
    main()
