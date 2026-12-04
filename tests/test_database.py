import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4

from fastapi import HTTPException

from app.database import _postgres_placeholders
from app.security import ROLES, AccessStore, Principal
from app.tools.migrate_sqlite import collect_sources


class DatabaseAdapterTests(TestCase):
    def test_qmark_conversion_does_not_change_quoted_text(self):
        self.assertEqual(
            _postgres_placeholders("SELECT ?, '?' AS literal, \"?\" AS identifier, ?"),
            "SELECT %s, '?' AS literal, \"?\" AS identifier, %s",
        )

    def test_independent_local_store_instances_share_credentials_and_sessions(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "access.sqlite3"
            first = AccessStore(path)
            second = AccessStore(path)
            credential_id, token = first.issue("sample-org", "operator", "operator", {"chat:run"}, 600)
            principal = second.authenticate(token)
            self.assertEqual(principal.tenant, "sample-org")
            second.register_session(principal, "session-1", '["sample-org","operator","session-1"]')
            self.assertEqual(first.active_sessions("sample-org"), ['["sample-org","operator","session-1"]'])
            self.assertTrue(first.revoke(credential_id))
            self.assertIsNone(second.authenticate(token))

    def test_approval_request_is_idempotent_and_only_one_concurrent_review_wins(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "access.sqlite3"
            requester_store = AccessStore(path)
            reviewer_store = AccessStore(path)
            _, _ = requester_store.issue("sample-org", "requester", "operator", {"protocol:request"}, 600)
            reviewer_store.issue("sample-org", "reviewer", "analyst", {"protocol:approve"}, 600)
            requester = Principal("sample-org", "requester", ROLES["operator"])
            reviewer = Principal("sample-org", "reviewer", ROLES["analyst"])
            digest = hashlib.sha256(b"synthetic approval").hexdigest()
            approval_id = requester_store.request_approval(requester, digest)
            self.assertEqual(requester_store.request_approval(requester, digest), approval_id)

            def approve():
                try:
                    reviewer_store.approve(reviewer, approval_id, digest)
                    return "approved"
                except HTTPException:
                    return "conflict"

            with ThreadPoolExecutor(max_workers=2) as workers:
                results = list(workers.map(lambda _: approve(), range(2)))
            self.assertCountEqual(results, ["approved", "conflict"])

    def test_migration_snapshot_reads_legacy_audit_without_mutating_source(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            audit_directory = root / "audit"
            audit_directory.mkdir()
            source = audit_directory / "sample-org.sqlite3"
            event = {"timestamp": "2026-12-03T00:00:00Z", "decision": "NEGADO"}
            with closing(sqlite3.connect(source)) as db:
                db.execute(
                    """CREATE TABLE audit (
                       id TEXT PRIMARY KEY, operation TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
                       event TEXT NOT NULL, opening TEXT NOT NULL, commitment TEXT UNIQUE NOT NULL,
                       state TEXT NOT NULL, transaction_hash TEXT UNIQUE)"""
                )
                db.execute("INSERT INTO audit VALUES (?,?,?,?,?,?,?,NULL)", (
                    str(uuid4()), str(uuid4()), "synthetic-fingerprint", json.dumps(event),
                    "a" * 64, "b" * 64, "awaiting_signature",
                ))
                db.commit()
            before = hashlib.sha256(source.read_bytes()).hexdigest()
            args = type("MigrationArgs", (), {
                "security_db": None, "payments_db": None, "audit_directory": str(audit_directory),
            })()
            _, records = collect_sources(args)
            after = hashlib.sha256(source.read_bytes()).hexdigest()
            self.assertEqual(before, after)
            self.assertEqual(len(records["audit"]), 1)
            self.assertEqual(records["audit"][0]["tenant"], "sample-org")
            self.assertEqual(records["audit"][0]["created_at"], event["timestamp"])
