import unittest
from unittest.mock import patch

from app.tools import concordium_registry as registry


class RegistryTests(unittest.IsolatedAsyncioTestCase):
    async def test_outcomes(self):
        for row, expected_hash, outcome in (
            (None, "a" * 64, "not_found"),
            ({"status": "Revoked"}, "a" * 64, "revoked"),
            ({"status": "Active"}, "a" * 64, "verified"),
            ({"status": "Active"}, "b" * 64, "unverified"),
        ):
            record = None if row is None else registry.AgentRecord(
                network="testnet", token_id="33", owner_account="fixture",
                metadata_hash_hex="a" * 64, **row,
            )
            with self.subTest(outcome=outcome), patch.object(registry, "lookup_agent", return_value=record):
                result = await registry.verify_agent(33, "fixture", expected_hash)
                self.assertEqual(result.status, outcome)

    async def test_unavailable_fails_closed(self):
        with patch.object(registry, "lookup_agent", side_effect=registry.RegistryUnavailable):
            result = await registry.verify_agent(33, "fixture", "a" * 64)
        self.assertEqual(result.status, "unavailable")

    async def test_rejects_wrong_contract_and_token(self):
        with patch.object(registry, "_read_tool", return_value={"cis8004_contract": {"index": 10082, "subindex": 0}}):
            with self.assertRaises(registry.RegistryUnavailable):
                await registry.lookup_agent(33)
        with self.assertRaises(ValueError):
            await registry.lookup_agent(-1)

        contract = {"cis8004_contract": {"index": 12802, "subindex": 0}}
        mismatch = {"network": "testnet", "token_id": "34", "owner_account": "fixture",
                    "metadata_hash_hex": "a" * 64, "status": "Active"}
        with patch.object(registry, "_read_tool", side_effect=[contract, mismatch]):
            with self.assertRaises(registry.RegistryUnavailable):
                await registry.lookup_agent(33)
