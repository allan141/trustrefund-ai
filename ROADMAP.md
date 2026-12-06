# Roadmap

The project deadline is December 9, 2026, as supplied by the project brief.

| Stage | Deliverables | Acceptance |
| --- | --- | --- |
| Foundation | Direct Gemini, authorized demo index, application and MCP validation, local source history | Reproducible synthetic baseline and traceable findings |
| Trust | Official read-only Testnet Registry MCP client, token 1532 and Verified by Concordium badge | Owner, active status and hosted Agent Card hash verified against the finalized Testnet record. See [Concordium identity](docs/CONCORDIUM_IDENTITY.md). |
| Reimbursement correctness | Guard predicates and response/state separation described in the implementation plan | Boundary regressions and follow-ups that preserve the last decision |
| Audit | Versioned events, private persistence, protected verification API and Testnet anchor | Synthetic proof confirmed against a finalized owner-signed transaction. See [Cryptographic audit trail](docs/CRYPTOGRAPHIC_AUDIT.md). |
| Enterprise authentication and security | Individual credentials, RBAC, local tenant isolation, request quotas and approval controls | Verify authorization, rotation and tenant boundaries. See [Security architecture](docs/SECURITY_ARCHITECTURE.md). |
| Phase 03 — identity, database security, secrets, and observability | Entra OIDC/JWKS validation and MSAL PKCE path; forced PostgreSQL RLS with HMAC-authenticated tenant context; separated roles; Managed Identity/Key Vault resolver; opt-in content-free OpenTelemetry | The synthetic local PostgreSQL 16 cluster validated the migrations, all five PostgreSQL opt-in integration tests, app-role `NOBYPASSRLS`, forced RLS, rejection of forged tenant settings, and signed checkpoint isolation. New and migrated schemas were exercised; backup/restore and SQLite migration are documented with validation evidence in the local Phase 03.1 report. The Docker Compose runtime and all Azure services remain unvalidated; no Azure resources or credits were used. See [enterprise identity, secrets, and observability](docs/IDENTITY_KEY_VAULT_OBSERVABILITY.md). |
| Phase 04 — Azure Bicep infrastructure | Modular subscription/resource-group templates for VNet, PostgreSQL Flexible Server, ACR, private Key Vault, Managed Identities, Container Apps, manual migrations, monitoring alerts and budget alerts | Bicep build/lint and both parameter builds passed locally; Pytest and Compose configuration checks passed. These are static/local checks only. Azure provider registration, account offers, exact total below the $45 gate, secret bootstrap connectivity, reviewed image digests, RAG artifact authorization and a reviewed `what-if` remain deployment gates. This phase created no Azure resources and did not register providers. See [Bicep deployment architecture](docs/azure/bicep-architecture.md). |
| Demo | Enterprise workspace for claims, approvals, auditing, identity and simulated commerce | Role-separated browser walkthrough, responsive screenshots and real Testnet proof. See [Dashboard](docs/DASHBOARD.md). |
| Phase 02 — PostgreSQL and distributed readiness | Alembic schema, shared application state, PostgreSQL LangGraph checkpoints, safe SQLite snapshot migration, readiness probes and rootless runtime images | Unit and PostgreSQL integration tests, schema restore, and Compose configuration were exercised locally. Multi-process API and Compose runtime evidence remain pending Docker availability. See [PostgreSQL operations](docs/POSTGRESQL_OPERATIONS.md). |
| Optional payments | x402 v2 HTTP simulation for synthetic fixture verification | Local challenge, separate approval and repeatable result. Live settlement depends on a compatible Testnet facilitator and manual signing. See [Payments](docs/PAYMENTS.md). |

## Phase 11 preparation

Use the [Phase 10 quality and telemetry baseline](docs/QUALITY_AND_OBSERVABILITY.md) for deployment acceptance. Complete the PostgreSQL integration, two-instance, restore and security acceptance gates in [PostgreSQL operations](docs/POSTGRESQL_OPERATIONS.md) before scaling the API or serving production data. Keep the dashboard and API in one Azure Container App for the initial deployment; Azure Static Web Apps is deferred. The Entra, Key Vault, and OpenTelemetry paths are implemented locally but await authorized Azure configuration and validation.

## Final delivery work — GitHub automation and Azure deployment gate

| Workstream | Deliverables | Acceptance / current status |
| --- | --- | --- |
| GitHub CI | Python tests, PostgreSQL 16 integration and restore, synthetic SQLite import, Playwright, frontend checks, dependency/security audits, Compose smoke, image scan, and Bicep validation | Workflows are authored locally. GitHub execution is pending publication and reconciliation with the existing public `main`; no workflow result is claimed. |
| OIDC preflight | Manually dispatched, read-only Azure identity check and Bicep `what-if`; no static client secret | Workflow stays disabled until repository variables, federation, and a protected environment are deliberately configured. |
| Azure demo | Approved Bicep topology, synthetic runtime, cost alerts, and manual deployment plan | Not deployed. Provisioning is blocked until the account offer, permissions, resource prices, RAG artifact strategy, and consolidated cost under the $45 approval gate are verified and explicitly approved. |
| Portfolio release | English README, existing dashboard screenshot, evaluator walkthrough, and reproducible local setup | README and walkthrough updated. No hosted demo URL and no v1.0.0 release; provenance, lint, cloud, and integrated evidence remain open. |

### Final delivery acceptance notes

- The latest local Python run after the final changes reported 71 passed, 6 skipped, 20 warnings, and 27 subtests passed; PostgreSQL tests were opt-in and skipped because no disposable PostgreSQL instance was available.
- Local Playwright evidence (4 passing tests) exercised real UI/API routes with a deterministic synthetic graph fixture, not live Gemini, production RAG, PostgreSQL, or MCP in one transaction.
- Existing full-Ruff findings and code/corpus provenance blockers remain release gates.
- Do not provision Azure, register an Entra application, sign a Concordium transaction, or publish a release through the CI workflows.
