# Cryptographic audit trail

## Architecture decision

Use Concordium Testnet's native `RegisterData` account transaction to anchor a 32-byte SHA-256 commitment. The protocol authenticates the sender and exposes the registered bytes in a finalized transaction. This avoids deploying a contract and allocating mutable registry metadata per decision. Require the signer to match the configured owner of active CIS-8004 token 1532 and verify the pinned Agent Card through the existing trust policy. [RegisterData](https://docs.concordium.com/concordium-net-sdk/api/Concordium.Sdk.Transactions.RegisterData.html) · [Node protocol](https://docs.concordium.com/concordium-grpc-api/)

Store versioned audit events and a random 256-bit opening off-chain. Use a domain-separated hash over the opening and deterministic event bytes. Expose the opening only to authorized verifiers. Keep handoff and reconciliation independent from the decision request, with shared durable storage and conditional state transitions for concurrent workers. The owner approves and signs each anchor.

The sender and transaction timing remain publicly visible. Current registry checks do not establish historical ownership after transfer. An anchor proves that the owner committed to those bytes, while the underlying event and evidence still require independent review. Avoid storing patient data, documents, or user-supplied conversation text in audit events.

## Commitment and provenance

Schema v1 stores a UUID, a UTC timestamp with microseconds, a ruleset version, a decision code, sorted unique policy citation IDs, and the Testnet registry, token, owner, Card URI and Card SHA-256. The event uses an ASCII JSON encoding with lexicographically sorted keys, no whitespace outside strings and no floating-point fields. The commitment is `SHA-256(ASCII("TrustRefund AI audit commitment v1") || 0x00 || opening || canonical_event)`. The opening is 32 random bytes generated once and retained on a successful insert. Equivalent objects with the same opening produce the same digest. Independent records use independent openings.

Confirmation recomputes the digest, checks the pinned active identity and Agent Card, then reads the finalized transaction from the official Testnet node. Its genesis, sender, transaction kind, hash and exact registered bytes must agree. The Proof API uses current identity. Preserve independent historical chain evidence if verification must survive owner transfer, revocation or a Card rotation. A stolen owner wallet or write access to the application's trust configuration is outside this proof's guarantees. Public chain observers can correlate batches by owner and timing.

## Persistence and access

Set `TRUSTREFUND_AUDIT_DIRECTORY` and `TRUSTREFUND_AUDIT_RULES_VERSION` alongside the existing identity pins. Issue individual scoped credentials using the [security architecture](SECURITY_ARCHITECTURE.md). Give private tenant databases and backups restrictive filesystem permissions. Use TLS outside loopback. The API sends `Cache-Control: no-store` for authorized storage responses. Do not log credentials or audit openings.

An authenticated chat caller can send `X-Audit-Operation-Id` with a UUID to request auditing of the decision returned by `/chat`. Reuse that UUID for retries of the same decision. The response exposes the durable ID through `X-Audit-Event-Id`. The synthetic demo also uses the protected direct event ingestion endpoint. Keep actual medical records, session IDs, conversation text and monetary amounts out of this integration.

| Operation | Endpoint |
| --- | --- |
| Ingest or replay sanitized facts | `POST /audit/v1/events` |
| Retrieve event and opening | `GET /audit/v1/events/{event_id}` |
| Export unsigned commitment | `GET /audit/v1/events/{event_id}/unsigned` |
| Attach the public hash returned by the wallet | `PUT /audit/v1/events/{event_id}/receipt` |
| Reconcile or reverify | `POST /audit/v1/events/{event_id}/verify` |
| Enumerate submitted records | `GET /audit/v1/pending?limit=100&after=<last-id>` |

SQLite WAL and unique constraints serialize competing writers. A separate reconciler can page through submitted IDs and invoke verification without relying on the process that created the record. Node failures leave records submitted for retry. Finalized matching receipts move to confirmed and finalized mismatches move to rejected. An unknown hash remains submitted for operator investigation. Preserve the public transaction hash if the wallet returns it before the application records it. Never resubmit merely because finality is delayed.

This implementation supports multiple processes sharing a local database on one host. Multi-host deployments need a shared transactional database behind the storage contract and a scheduler with retry backoff. Use the current verification endpoints for polling. The chat graph and audit insert are separate operations, so the operation ID deduplicates the audit record and does not make every chat side effect exactly-once. The wallet and chain can still accept separate transactions containing the same data. Database uniqueness prevents duplicate audit records and receipt claims.

## Synthetic demonstration

### Verified Testnet result

The official Testnet node confirmed the finalized `RegisterData` transaction and returned the registered owner of token `1532` as its sender. The protected Audit API matched its 32-byte payload to the locally recomputed commitment and transitioned the event from `submitted` to `confirmed`. Changing the decision in a copy of the event while retaining the opening caused the verifier to reject the proof. The original event and opening remain private. [CCDExplorer Testnet transaction](https://ccdexplorer.io/testnet/transaction/f851f5713f4d9855b09091d44119e54499d1c9ceffef45b752a8c5c66d81b73c) · [Official agent badge](https://agent-registry-mcp.concordium.com/v1/check-badge/JyP9YeEngjHhvMPUu2xn9?network=testnet)

The public commitment is `7e5399b19d3c44985a88cfe1b0869f1197f3a9a564af76c41d35982592b1bcfd`.

### Reproduce the demonstration

1. Install the Python requirements and run `npm ci` and `npm run build` in `audit-chain/`. Use Node.js 22 or later for the SDK. Run the Python API locally with the repository's verified Testnet identity pins and the audit environment variables above. The API container includes the Node receipt adapter. Serve the wallet review page separately on loopback.
2. Run `python -m app.tools.audit_demo --operation-id <new-uuid>` with separate `TRUSTREFUND_OPERATOR_TOKEN` and `TRUSTREFUND_RECONCILER_TOKEN` client credentials issued for the same tenant. It stores synthetic policy references and exports only the unsigned handoff to the ignored `audit-local/` directory.
3. Serve `audit-chain/` on loopback with `python -m http.server 8767 --bind 127.0.0.1 --directory audit-chain`, open `http://127.0.0.1:8767/`, and load the unsigned handoff. Connect the registered owner, choose to review the 32-byte `RegisterData` payload and confirm the fee in the Testnet wallet. Signing and broadcast require the owner.
4. Attach the returned hash using the receipt endpoint, then call verify until finalized. Inspect the receipt independently using the Testnet explorer. Recompute the commitment offline with the event and opening if authorized to receive them.

Run `python -m unittest discover -s tests -v` with `mcp/` on `PYTHONPATH`. Tests cover deterministic hashing, tampering, concurrent deduplication, access checks, wrong signers, digest mismatch, and pending recovery. Mock receipts exercise finalization branches independently of wallet access.
