# Roadmap

The project deadline is December 9, 2026, as supplied by the project brief.

| Stage | Deliverables | Acceptance |
| --- | --- | --- |
| Foundation | Direct Gemini, authorized demo index, application and MCP validation, local source history | Reproducible synthetic baseline and traceable findings |
| Trust | Official read-only Testnet Registry MCP client, token 1532 and Verified by Concordium badge | Owner, active status and hosted Agent Card hash verified against the finalized Testnet record. See [Concordium identity](docs/CONCORDIUM_IDENTITY.md). |
| Reimbursement correctness | Guard predicates and response/state separation described in the implementation plan | Boundary regressions and follow-ups that preserve the last decision |
| Audit | Cryptographic commitment to a synthetic reimbursement audit event | Verify commitment integrity without health or identity data on-chain |
| Demo | Professional UI, dashboard and recoverable end-to-end flow | Rehearsed demo with a documented failure path |
| Optional payments | x402 feasibility on the intended test infrastructure | Demonstrated compatibility, zero real funds, separate from adjudication |

## Phase 06 preparation

Define a versioned audit event for synthetic reimbursement decisions and specify its deterministic byte encoding. Keep event contents off-chain and commit only a cryptographic digest on Testnet. Prototype the unsigned transaction handoff and verify the finalized commitment by recomputing the digest from the retained event. Cover modified events, duplicate submissions and unavailable infrastructure in tests.
