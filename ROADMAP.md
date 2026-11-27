# Roadmap

The project deadline is December 9, 2026, as supplied by the project brief.

| Stage | Deliverables | Acceptance |
| --- | --- | --- |
| Foundation | Direct Gemini, authorized demo index, application and MCP validation, local source history | Reproducible synthetic baseline and traceable findings |
| Trust | Official read-only Testnet Registry MCP client, token 1532 and Verified by Concordium badge | Owner, active status and hosted Agent Card hash verified against the finalized Testnet record. See [Concordium identity](docs/CONCORDIUM_IDENTITY.md). |
| Reimbursement correctness | Guard predicates and response/state separation described in the implementation plan | Boundary regressions and follow-ups that preserve the last decision |
| Audit | Versioned events, private persistence, protected verification API and Testnet anchor | Synthetic proof confirmed against a finalized owner-signed transaction. See [Cryptographic audit trail](docs/CRYPTOGRAPHIC_AUDIT.md). |
| Enterprise authentication and security | Individual credentials, RBAC, local tenant isolation, request quotas and approval controls | Verify authorization, rotation and tenant boundaries. See [Security architecture](docs/SECURITY_ARCHITECTURE.md). |
| Demo | Professional UI, dashboard and recoverable end-to-end flow | Rehearsed demo with a documented failure path |
| Optional payments | x402 v2 HTTP simulation for synthetic fixture verification | Local challenge, separate approval and repeatable result. Live settlement depends on a compatible Testnet facilitator and manual signing. See [Payments](docs/PAYMENTS.md). |

## Demo preparation

Build the Phase 09 synthetic demo interface around scoped identities, tenant-safe session routing and explicit approval. Expose audit status and the existing Testnet proof without publishing private audit openings. Include optional simulated commerce, a denial path and recovery from an unavailable backend. Keep PostgreSQL, Redis and OIDC adoption on the distributed-deployment track.
