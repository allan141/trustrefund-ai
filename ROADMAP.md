# Roadmap

The project deadline is December 9, 2026, as supplied by the project brief.

| Stage | Deliverables | Acceptance |
| --- | --- | --- |
| Foundation | Direct Gemini, authorized demo index, application and MCP validation, local source history | Reproducible synthetic baseline and traceable findings |
| Trust | Official read-only Testnet Registry MCP client, token 1532 and Verified by Concordium badge | Owner, active status and hosted Agent Card hash verified against the finalized Testnet record. See [Concordium identity](docs/CONCORDIUM_IDENTITY.md). |
| Reimbursement correctness | Guard predicates and response/state separation described in the implementation plan | Boundary regressions and follow-ups that preserve the last decision |
| Audit | Versioned events, private persistence, protected verification API and unsigned Testnet handoff | Confirm the synthetic anchor after manual owner approval. See [Cryptographic audit trail](docs/CRYPTOGRAPHIC_AUDIT.md). |
| Demo | Professional UI, dashboard and recoverable end-to-end flow | Rehearsed demo with a documented failure path |
| Optional payments | x402 feasibility on the intended test infrastructure | Demonstrated compatibility, zero real funds, separate from adjudication |

## Phase 06 acceptance

The synthetic audit flow prepares an owner-approved RegisterData transaction. After manual approval, attach the public hash and confirm the commitment with the Testnet node. Evaluate a shared database before deploying workers across multiple hosts.
