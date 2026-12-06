"""Read-only client for the official Concordium Testnet Agent Registry MCP."""

from __future__ import annotations

import json
import re
from typing import Literal

import anyio
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, ValidationError

from app.telemetry import measured
from mcp import ClientSession

ENDPOINT = "https://agent-registry-mcp.concordium.com/mcp"
NETWORK = "testnet"
CONTRACT = (12802, 0)
MAX_TOKEN = 2**64 - 1


class RegistryUnavailable(RuntimeError):
    """The tool failed or returned data outside the expected contract."""


class AgentRecord(BaseModel):
    network: Literal["testnet"]
    token_id: str
    owner_account: str
    metadata_hash_hex: str
    status: Literal["Active", "Revoked"]
    agent_uri: str | None = None


class Verification(BaseModel):
    status: Literal["verified", "not_found", "revoked", "unverified", "unavailable"]


async def _read_tool(
    name: Literal["network_status", "contract_info", "agent_registry_capabilities", "agent_of"],
    **arguments: str,
) -> dict | None:
    payload = await call_registry_tool(name, **arguments)
    if payload is None and name == "agent_of":
        return None
    if not isinstance(payload, dict) or payload.get("network") != NETWORK:
        raise RegistryUnavailable("Registry response could not be bound to Testnet.")
    return payload


@measured("dependency", "concordium_registry_mcp")
async def call_registry_tool(tool: str, **arguments) -> dict | None:
    """Only allow Testnet reads and pure payload builders."""
    if tool not in {
        "network_status", "contract_info", "agent_registry_capabilities", "agent_of",
        "build_agent_card", "build_register", "verify_agent_card", "build_agent_badge", "check_badge",
    }:
        raise ValueError("Unsupported registry tool.")
    try:
        with anyio.fail_after(15):
            async with streamable_http_client(ENDPOINT) as (reader, writer, _), ClientSession(
                reader, writer,
            ) as session:
                await session.initialize()
                result = await session.call_tool(tool, {**arguments, "network": NETWORK})
        if result.isError:
            raise RegistryUnavailable("Registry rejected the request.")
        payload = result.structuredContent
        if payload is None:
            if len(result.content) != 1 or result.content[0].type != "text":
                raise RegistryUnavailable("Unexpected registry response format.")
            payload = json.loads(result.content[0].text)
        if payload is None and tool == "agent_of":
            return None
        if not isinstance(payload, dict) or payload.get("network", NETWORK) != NETWORK:
            raise RegistryUnavailable("Registry response could not be bound to Testnet.")
        return payload
    except RegistryUnavailable:
        raise
    except Exception as error:  # noqa: BLE001 - provider failures are normalized without remote response data
        raise RegistryUnavailable(f"Registry call failed ({type(error).__name__}).") from None


async def _confirm_contract() -> dict:
    payload = await _read_tool("contract_info")
    coordinates = (payload or {}).get("cis8004_contract")
    if not isinstance(coordinates, dict) or (coordinates.get("index"), coordinates.get("subindex")) != CONTRACT:
        raise RegistryUnavailable("Unexpected Testnet CIS-8004 contract.")
    return payload


async def registry_status() -> dict:
    """Check the chain, pinned contract, and available read tools."""
    network = await _read_tool("network_status")
    contract = await _confirm_contract()
    capabilities = await _read_tool("agent_registry_capabilities")
    tools = (capabilities or {}).get("available_tools")
    height = (network or {}).get("latest_block_height")
    if type(height) is not int or height <= 0 or not isinstance(tools, list) or "agent_of" not in tools:
        raise RegistryUnavailable("Testnet metadata or lookup capability is missing.")
    return {"network": NETWORK, "latest_block_height": height,
            "cis8004_contract": contract["cis8004_contract"], "lookup_available": True}


async def lookup_agent(token_id: int) -> AgentRecord | None:
    if type(token_id) is not int or not 0 <= token_id <= MAX_TOKEN:
        raise ValueError("Agent token ID must be an unsigned 64-bit integer.")
    await _confirm_contract()
    payload = await _read_tool("agent_of", token_id=str(token_id))
    if payload is None:
        return None
    try:
        record = AgentRecord.model_validate(payload)
    except ValidationError:
        raise RegistryUnavailable("Invalid Testnet agent record.") from None
    if record.token_id != str(token_id):
        raise RegistryUnavailable("Registry response does not match the requested token.")
    return record


async def verify_agent(token_id: int, expected_owner: str, expected_hash: str) -> Verification:
    """Verify an active registry binding against a trusted owner and card hash."""
    if not expected_owner or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_hash):
        raise ValueError("An expected owner and SHA-256 card hash are required.")
    try:
        record = await lookup_agent(token_id)
    except RegistryUnavailable:
        return Verification(status="unavailable")
    if record is None:
        return Verification(status="not_found")
    if record.status == "Revoked":
        return Verification(status="revoked")
    if record.owner_account != expected_owner or record.metadata_hash_hex.lower() != expected_hash.lower():
        return Verification(status="unverified")
    return Verification(status="verified")


async def smoke_test() -> None:
    """Probe the live Testnet service plus a public and a missing token."""
    print(json.dumps(await registry_status()))
    public = await lookup_agent(0)
    print("Public Testnet token 0:", public.status if public else "not found")
    absent = await lookup_agent(MAX_TOKEN)
    print("Maximum u64 token:", absent.status if absent else "not found")


if __name__ == "__main__":
    try:
        anyio.run(smoke_test)
    except RegistryUnavailable as error:
        raise SystemExit(str(error)) from None
