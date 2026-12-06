"""Prepare unsigned CIS-8004 registration for an externally signed Testnet wallet."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import anyio
import httpx

from app.telemetry import measured
from app.tools.agent_cards import (
    validate_owner,
    validate_uri,
    verify_card_bytes,
    write_versioned,
)
from app.tools.concordium_registry import (
    CONTRACT,
    NETWORK,
    _confirm_contract,
    call_registry_tool,
)


@measured("dependency", "agent_card")
async def fetch_card(uri: str) -> bytes:
    """Fetch the exact bytes from an operator-configured HTTPS URL."""
    validate_uri(uri)
    content = bytearray()
    with anyio.fail_after(10):
        async with (
            httpx.AsyncClient(timeout=5, follow_redirects=False) as client,
            client.stream("GET", uri) as response,
        ):
                response.raise_for_status()
                async for chunk in response.aiter_bytes(chunk_size=8192):
                    if len(content) + len(chunk) > 65_536:
                        raise ValueError("Agent Card exceeds 64 KiB.")
                    content.extend(chunk)
    return bytes(content)


def validate_registration(payload: dict, owner: str, uri: str, digest: str) -> dict:
    uri_bytes = uri.encode("utf-8")
    # CIS-8004 register with a URI, SHA-256, no external reference and no metadata entries.
    expected_parameter = (
        b"\x01" + len(uri_bytes).to_bytes(4, "little") + uri_bytes
        + b"\x01" + bytes.fromhex(digest) + b"\x00" * 5
    )
    if (
        payload.get("network") != NETWORK or payload.get("sender") != owner
        or payload.get("contract_address") != {"index": CONTRACT[0], "subindex": CONTRACT[1]}
        or payload.get("receive_name") != "CIS-8004.register"
        or payload.get("parameter_hex", "").lower() != expected_parameter.hex()
        or type(payload.get("suggested_energy")) is not int or payload["suggested_energy"] <= 0
    ):
        raise ValueError("Unsigned transaction differs from the expected Testnet parameters.")
    return {
        "network": NETWORK,
        "sender": owner,
        "contract_address": payload["contract_address"],
        "receive_name": payload["receive_name"],
        "parameter_hex": expected_parameter.hex(),
        "suggested_energy": payload["suggested_energy"],
        "amount_micro_ccd": 0,
        "agent_uri": uri,
        "metadata_hash_hex": digest,
    }


async def prepare_registration(owner: str, uri: str, content: bytes, digest: str) -> dict:
    validate_owner(owner)
    digest = verify_card_bytes(content, uri, digest)
    if await fetch_card(uri) != content:
        raise ValueError("Hosted Agent Card bytes differ from the validated local artifact.")
    await _confirm_contract()
    payload = await call_registry_tool("build_register", sender=owner, agent_uri=uri, metadata_hash_hex=digest)
    if not payload:
        raise ValueError("Registration builder returned no payload.")
    return validate_registration(payload, owner, uri, digest)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--uri", required=True)
    parser.add_argument("--card", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--directory", type=Path, default=Path("identity-local"))
    args = parser.parse_args()
    transaction = await prepare_registration(args.owner, args.uri, args.card.read_bytes(), args.sha256)
    print(write_versioned(args.directory, "unsigned-registration.json",
                          (json.dumps(transaction, indent=2) + "\n").encode("utf-8")))


if __name__ == "__main__":
    anyio.run(main)
