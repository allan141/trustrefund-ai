"""Gate sensitive local operations on a pinned, verified Testnet identity."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Literal

import httpx

from app.tools.agent_cards import validate_owner, validate_uri, verify_card_bytes
from app.tools.agent_registration import fetch_card
from app.tools.concordium_registry import MAX_TOKEN, RegistryUnavailable, lookup_agent

TrustStatus = Literal["verified", "not_configured", "not_found", "revoked", "tampered", "unavailable"]


@dataclass(frozen=True)
class TrustedIdentity:
    token_id: int
    owner: str
    uri: str
    sha256: str

    def __post_init__(self) -> None:
        if type(self.token_id) is not int or not 0 <= self.token_id <= MAX_TOKEN:
            raise ValueError("Expected a valid Testnet token ID.")
        validate_owner(self.owner)
        validate_uri(self.uri)
        if not re.fullmatch(r"[0-9a-fA-F]{64}", self.sha256):
            raise ValueError("Expected a SHA-256 Agent Card pin.")


class AgentTrustDenied(RuntimeError):
    """The configured identity did not authorize a sensitive operation."""


async def check_trust(identity: TrustedIdentity) -> TrustStatus:
    try:
        record = await lookup_agent(identity.token_id)
    except RegistryUnavailable:
        return "unavailable"
    if record is None:
        return "not_found"
    if record.status == "Revoked":
        return "revoked"
    if (
        record.owner_account != identity.owner or record.agent_uri != identity.uri
        or record.metadata_hash_hex.lower() != identity.sha256.lower()
    ):
        return "tampered"
    try:
        card = await fetch_card(identity.uri)
    except ValueError:
        return "tampered"
    except (httpx.HTTPError, TimeoutError):
        return "unavailable"
    try:
        verify_card_bytes(card, identity.uri, identity.sha256)
    except (ValueError, TypeError):
        return "tampered"
    return "verified"


async def require_protocol_identity() -> None:
    # Trust is pinned by deployment configuration, never by conversational input.
    try:
        identity = TrustedIdentity(
            int(os.environ["TRUSTREFUND_AGENT_TOKEN_ID"]),
            os.environ["TRUSTREFUND_AGENT_OWNER"],
            os.environ["TRUSTREFUND_AGENT_CARD_URI"],
            os.environ["TRUSTREFUND_AGENT_CARD_SHA256"],
        )
    except (KeyError, ValueError):
        raise AgentTrustDenied("Protocol identity is not configured.") from None
    status = await check_trust(identity)
    if status != "verified":
        raise AgentTrustDenied(f"Protocol identity check failed ({status}).")
