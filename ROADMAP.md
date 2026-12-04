# Roadmap

The project deadline is December 9, 2026, as supplied by the project brief.

| Stage | Deliverables | Acceptance |
| --- | --- | --- |
| Foundation | Direct Gemini, authorized demo index, application and MCP validation, local source history | Reproducible synthetic baseline and traceable findings |
| Trust | Official read-only Testnet Registry MCP client, token 1532 and Verified by Concordium badge | Owner, active status and hosted Agent Card hash verified against the finalized Testnet record. See [Concordium identity](docs/CONCORDIUM_IDENTITY.md). |
| Reimbursement correctness | Guard predicates and response/state separation described in the implementation plan | Boundary regressions and follow-ups that preserve the last decision |
| Audit | Versioned events, private persistence, protected verification API and Testnet anchor | Synthetic proof confirmed against a finalized owner-signed transaction. See [Cryptographic audit trail](docs/CRYPTOGRAPHIC_AUDIT.md). |
| Enterprise authentication and security | Individual credentials, RBAC, local tenant isolation, request quotas and approval controls | Verify authorization, rotation and tenant boundaries. See [Security architecture](docs/SECURITY_ARCHITECTURE.md). |
| Phase 03 — identity, database security, secrets, and observability | Entra OIDC/JWKS validation and MSAL PKCE path; forced PostgreSQL RLS and separated roles; Managed Identity/Key Vault resolver; opt-in content-free OpenTelemetry | Synthetic unit tests and offline migration generation passed. The opt-in PostgreSQL RLS tests were skipped because no Docker/PostgreSQL test server was available. Azure app registration, Key Vault references, Azure PostgreSQL migration, Application Insights export and production ingress remain unvalidated and require authorized cloud setup. See [enterprise identity, secrets, and observability](docs/IDENTITY_KEY_VAULT_OBSERVABILITY.md). |
| Demo | Enterprise workspace for claims, approvals, auditing, identity and simulated commerce | Role-separated browser walkthrough, responsive screenshots and real Testnet proof. See [Dashboard](docs/DASHBOARD.md). |
| Phase 02 — PostgreSQL and distributed readiness | Alembic schema, shared application state, PostgreSQL LangGraph checkpoints, safe SQLite snapshot migration, readiness probes and rootless runtime images | Unit and PostgreSQL integration tests, schema restore, and Compose configuration were exercised locally. Multi-process API and Compose runtime evidence remain pending Docker availability. See [PostgreSQL operations](docs/POSTGRESQL_OPERATIONS.md). |
| Optional payments | x402 v2 HTTP simulation for synthetic fixture verification | Local challenge, separate approval and repeatable result. Live settlement depends on a compatible Testnet facilitator and manual signing. See [Payments](docs/PAYMENTS.md). |

## Phase 11 preparation

Use the [Phase 10 quality and telemetry baseline](docs/QUALITY_AND_OBSERVABILITY.md) for deployment acceptance. Complete the PostgreSQL integration, two-instance, restore and security acceptance gates in [PostgreSQL operations](docs/POSTGRESQL_OPERATIONS.md) before scaling the API or serving production data. Keep the dashboard and API in one Azure Container App for the initial deployment; Azure Static Web Apps is deferred. The Entra, Key Vault, and OpenTelemetry paths are implemented locally but await authorized Azure configuration and validation.
