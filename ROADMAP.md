# Roadmap

The project deadline is December 9, 2026, as supplied by the project brief.

| Stage | Deliverables | Acceptance |
| --- | --- | --- |
| Foundation | Direct Gemini, authorized demo index, application and MCP validation, local source history | Reproducible synthetic baseline and traceable findings |
| Trust | Official read-only Testnet Registry MCP client, token 1532 and Verified by Concordium badge | Owner, active status and hosted Agent Card hash verified against the finalized Testnet record. See [Concordium identity](docs/CONCORDIUM_IDENTITY.md). |
| Reimbursement correctness | Guard predicates and response/state separation described in the implementation plan | Boundary regressions and follow-ups that preserve the last decision |
| Audit | Versioned events, private persistence, protected verification API and Testnet anchor | Synthetic proof confirmed against a finalized owner-signed transaction. See [Cryptographic audit trail](docs/CRYPTOGRAPHIC_AUDIT.md). |
| Enterprise authentication and security | Operator authentication, scoped authorization and credential lifecycle | Document role boundaries and test access denial, token rotation and sensitive audit-data handling |
| Demo | Professional UI, dashboard and recoverable end-to-end flow | Rehearsed demo with a documented failure path |
| Optional payments | x402 feasibility on the intended test infrastructure | Demonstrated compatibility, zero real funds, separate from adjudication |

## Phase 07 preparation

Define permissions for event readers, audit operators and reconciliation workers. Plan the migration from the deployment-wide bearer token to scoped identities, with negative authorization and credential rotation tests. Evaluate shared persistence before deploying workers across multiple hosts.
