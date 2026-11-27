"""Request or resume a synthetic service as an authenticated consumer agent."""

import argparse
import os
from uuid import UUID

import httpx

from app.payments import PATH, decode, encode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--operation", required=True, type=UUID)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    headers = {"Authorization": f"Bearer {os.environ['TRUSTREFUND_CONSUMER_TOKEN']}",
               "Idempotency-Key": str(args.operation)}
    with httpx.Client(base_url="http://127.0.0.1:8000", headers=headers, trust_env=False) as client:
        body = {"fixture": "missing-total"}
        response = client.post(PATH, json=body)
        if response.status_code != 402:
            response.raise_for_status()
            raise RuntimeError("Expected the simulation challenge.")
        offer = decode(response.headers["Payment-Required"])
        quote = offer["extensions"]["trustrefund-simulation"]["quoteId"]
        print(f"HTTP 402 · simulation quote {quote}")
        if args.resume:
            proof = {"x402Version": 2, "resource": offer["resource"], "accepted": offer["accepts"][0],
                     "payload": {"simulationQuote": quote}}
            result = client.post(PATH, json=body, headers={"Payment-Signature": encode(proof)})
            result.raise_for_status()
            print(result.json())
            print(decode(result.headers["Payment-Response"]))


if __name__ == "__main__":
    main()
