"""Build and verify versioned TrustRefund AI Agent Card artifacts."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
from pathlib import Path
from urllib.parse import urlsplit

import anyio

from app.tools.concordium_registry import NETWORK, call_registry_tool

PROFILE = {
    "name": "TrustRefund AI",
    "description": "Assists with synthetic healthcare reimbursement intake, policy retrieval and deterministic calculations.",
    "version": "0.4.0",
    "skills": [
        {"id": "intake", "name": "Claim intake", "description": "Collects synthetic claim facts and checks document requirements."},
        {"id": "policy", "name": "Policy evidence", "description": "Retrieves policy evidence and validates citations."},
        {"id": "calculation", "name": "Reimbursement calculation", "description": "Applies deterministic eligibility and financial rules."},
    ],
}
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def validate_owner(owner: str) -> str:
    if not 48 <= len(owner) <= 52 or any(char not in BASE58 for char in owner):
        raise ValueError("Expected a Base58Check Concordium account.")
    value = 0
    for char in owner:
        value = value * 58 + BASE58.index(char)
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    if len(raw) != 37 or raw[0] != 1:
        raise ValueError("Invalid Concordium account payload.")
    checksum = hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4]
    if not hmac.compare_digest(raw[-4:], checksum):
        raise ValueError("Invalid Concordium account checksum.")
    return owner


def validate_uri(uri: str) -> str:
    url = urlsplit(uri)
    if (
        not uri.isascii() or any(char.isspace() for char in uri)
        or url.scheme != "https" or not url.hostname or "." not in url.hostname
        or url.username or url.password or url.fragment or url.query
        or url.port not in (None, 443)
    ):
        raise ValueError("Expected a public HTTPS Agent Card URL without credentials, query or fragment.")
    return uri


def verify_card_bytes(content: bytes, expected_uri: str, expected_hash: str) -> str:
    validate_uri(expected_uri)
    digest = hashlib.sha256(content).hexdigest()
    if not hmac.compare_digest(digest, expected_hash.lower()):
        raise ValueError("Agent Card bytes do not match their SHA-256.")
    payload = json.loads(content.decode("utf-8"))
    if (
        not isinstance(payload, dict)
        or payload.get("url") != expected_uri
        or any(payload.get(key) != PROFILE[key] for key in ("name", "version", "description"))
        or not isinstance(payload.get("skills"), list)
        or any(not isinstance(skill, dict) for skill in payload["skills"])
        or [skill.get("id") for skill in payload["skills"]] != [skill["id"] for skill in PROFILE["skills"]]
    ):
        raise ValueError("Agent Card does not match the versioned TrustRefund profile and URL.")
    return digest


async def build_card(owner: str, uri: str) -> tuple[bytes, str]:
    owner, uri = validate_owner(owner), validate_uri(uri)
    payload = await call_registry_tool("build_agent_card", **PROFILE, owner_account=owner, agent_uri=uri)
    if (
        not payload or payload.get("network") != NETWORK
        or payload.get("owner_account") != owner or payload.get("agent_uri") != uri
        or payload.get("token_address") is not None
        or not isinstance(payload.get("agent_card_json"), str)
        or not isinstance(payload.get("metadata_hash_hex"), str)
    ):
        raise ValueError("Unexpected pre-registration Agent Card response.")
    content = payload["agent_card_json"].encode("utf-8")
    return content, verify_card_bytes(content, uri, payload["metadata_hash_hex"])


def write_versioned(directory: Path, filename: str, content: bytes) -> Path:
    version_dir = directory / PROFILE["version"]
    version_dir.mkdir(parents=True, exist_ok=True)
    path = version_dir / filename
    with path.open("xb") as artifact:
        artifact.write(content)
    return path


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("identity-local"))
    parser.add_argument("--owner", help="Public Testnet account")
    parser.add_argument("--uri", help="Public HTTPS Agent Card URL")
    args = parser.parse_args()
    if bool(args.owner) != bool(args.uri):
        parser.error("Provide both --owner and --uri, or generate a draft without either.")
    if args.owner:
        content, digest = await build_card(args.owner, args.uri)
        print(write_versioned(args.directory, "agent-card.json", content), digest)
    else:
        draft = {"state": "draft", "network": NETWORK, "profile": PROFILE}
        content = (json.dumps(draft, indent=2) + "\n").encode("utf-8")
        print(write_versioned(args.directory, "agent-card-draft.json", content))


if __name__ == "__main__":
    anyio.run(main)
