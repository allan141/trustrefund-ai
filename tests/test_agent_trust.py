import hashlib
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.security import Principal, current_principal
from app.tools import agent_trust
from app.tools.agent_cards import PROFILE
from app.tools.concordium_registry import RegistryUnavailable
from app.tools.mcp import open_protocol


class TrustTests(unittest.IsolatedAsyncioTestCase):
    async def test_sensitive_operation_is_blocked_when_unconfigured(self):
        context = current_principal.set(Principal("tenant", "operator", frozenset({"protocol:request"})))
        try:
            with patch.dict(os.environ, {"TRUSTREFUND_INSURER_ASSIGNMENTS": '{"tenant":{"operator":["fixture"]}}'},
                            clear=True), patch("app.tools.mcp._config") as tool, self.assertRaises(
                                agent_trust.AgentTrustDenied,
                            ):
                await open_protocol("fixture", {})
        finally:
            current_principal.reset(context)
        tool.assert_not_called()

    async def test_registered_active_pins_and_downloaded_bytes_are_required(self):
        uri = "https://example.org/card.json"
        content = json.dumps(PROFILE | {"url": uri}).encode()
        identity = SimpleNamespace(token_id=23, owner="fixture", uri=uri,
                                   sha256=hashlib.sha256(content).hexdigest())
        record = SimpleNamespace(status="Active", owner_account="fixture",
                                 agent_uri=uri, metadata_hash_hex=identity.sha256)
        with patch.object(agent_trust, "lookup_agent", return_value=record), \
             patch.object(agent_trust, "fetch_card", return_value=content) as fetch:
            self.assertEqual(await agent_trust.check_trust(identity), "verified")
            fetch.return_value = content + b"\n"
            self.assertEqual(await agent_trust.check_trust(identity), "tampered")
        for result, expected in ((None, "not_found"), (SimpleNamespace(status="Revoked"), "revoked")):
            with patch.object(agent_trust, "lookup_agent", return_value=result):
                self.assertEqual(await agent_trust.check_trust(identity), expected)
        with patch.object(agent_trust, "lookup_agent", side_effect=RegistryUnavailable):
            self.assertEqual(await agent_trust.check_trust(identity), "unavailable")
