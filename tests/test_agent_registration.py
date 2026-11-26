import hashlib
import json
import unittest
from unittest.mock import patch

from app.tools.agent_cards import PROFILE
from app.tools.agent_registration import prepare_registration, validate_registration


class HostedRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_byte_mismatch_blocks_registry_payload_builder(self):
        uri = "https://example.org/agent-card.json"
        card = json.dumps(PROFILE | {"url": uri}).encode("utf-8")
        digest = hashlib.sha256(card).hexdigest()

        with (
            patch("app.tools.agent_registration.validate_owner"),
            patch("app.tools.agent_registration.fetch_card", return_value=card + b"\n"),
            patch("app.tools.agent_registration._confirm_contract") as confirm,
            patch("app.tools.agent_registration.call_registry_tool") as builder,
        ):
            with self.assertRaisesRegex(ValueError, "Hosted Agent Card bytes differ"):
                await prepare_registration("fixture", uri, card, digest)
        confirm.assert_not_awaited()
        builder.assert_not_awaited()


class RegistrationTests(unittest.TestCase):
    def test_unsigned_payload_is_bound_to_testnet_owner_and_exact_card_parameters(self):
        uri = "https://example.org/agent-card.json"
        digest = "ab" * 32
        encoded = (b"\x01" + len(uri).to_bytes(4, "little") + uri.encode()
                   + b"\x01" + bytes.fromhex(digest) + b"\x00" * 5).hex()
        payload = {
            "network": "testnet", "sender": "fixture", "receive_name": "CIS-8004.register",
            "contract_address": {"index": 12802, "subindex": 0},
            "parameter_hex": encoded, "suggested_energy": 123,
        }
        self.assertEqual(validate_registration(payload, "fixture", uri, digest)["amount_micro_ccd"], 0)
        for changed in (
            {"network": "mainnet"}, {"sender": "other"}, {"parameter_hex": encoded + "00"},
            {"contract_address": {"index": 10082, "subindex": 0}},
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                validate_registration(payload | changed, "fixture", uri, digest)
