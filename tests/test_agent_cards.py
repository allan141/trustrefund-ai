import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from app.tools.agent_cards import PROFILE, verify_card_bytes, write_versioned


class AgentCardTests(unittest.TestCase):
    def test_hash_is_over_exact_bytes_and_versions_are_immutable(self):
        uri = "https://example.org/card.json"
        content = json.dumps(PROFILE | {"url": uri}).encode("utf-8")
        digest = hashlib.sha256(content).hexdigest()
        self.assertEqual(verify_card_bytes(content, uri, digest), digest)
        with self.assertRaises(ValueError):
            verify_card_bytes(content + b"\n", uri, digest)
        with TemporaryDirectory() as directory:
            path = write_versioned(Path(directory), "agent-card.json", content)
            self.assertEqual(path.read_bytes(), content)
            with self.assertRaises(FileExistsError):
                write_versioned(Path(directory), "agent-card.json", content)
