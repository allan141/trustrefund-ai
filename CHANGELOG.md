# Changelog

## Unreleased — final delivery preparation

- Added GitHub Actions workflows for Python and PostgreSQL tests, synthetic backup/restore, frontend browser checks, dependency/security audits, Compose smoke validation, image scanning, and Bicep validation.
- Added a manually dispatched, read-only Azure OIDC preflight. It performs a subscription check and Bicep `what-if`; it has no resource deployment step.
- Added a PostgreSQL opt-in test for importing a synthetic SQLite credential snapshot while preserving its source database.
- Expanded the README and added an evaluator walkthrough and Azure operations runbook with explicit demo, licensing, cost, and deployment limits.
- No Azure resources, external identities, hosted demo, GitHub Actions run, or release were created in this change.

## Phase 03.1 — Integrated security validation

- Added HMAC-authenticated PostgreSQL tenant context, protected key storage, fail-closed RLS helper functions, and a controlled key-rotation command.
- Fixed missing PostgreSQL commits for sessions, quotas, credential revocation, approvals, audit transitions, workspace snapshots, and simulated commerce records.
- Corrected PostgreSQL opt-in tests to use authenticated tenant context and the tenant-scoped LangGraph checkpointer.
- Added integration checks for forged session settings, absent/invalid tenant context, cross-tenant DML, runtime role limits, pool reuse, and checkpoint isolation.
- Added the key-bearing Alembic revision `20261204_0003`; offline SQL emission is refused to prevent disclosing key material.

## Unreleased

### Phase 04 — Azure Bicep infrastructure

- Added modular Azure Bicep templates for East US 2 networking, private PostgreSQL Flexible Server, ACR, Key Vault, separated managed identities, Container Apps, manual database migration, Application Insights, metric alerts, and subscription/resource-group budgets.
- Defaulted workload creation and public ingress to disabled; required secure database bootstrap, contact email, OCI image digests, and operator confirmation gates before later deployment.
- Documented the data flow, identity boundaries, migration release sequence, cost evidence, unresolved offer/pricing checks, and RAG artifact deployment blockers.
- No Azure resource was provisioned, no provider was registered, no Entra application was created, and no deployment or CI/CD was run.
- Packaged only tracked synthetic MCP scenarios in the MCP image build context so the private cloud simulator path can load its expected fixtures.

### Phase 04

- Separate closed-claim follow-up interpretation from factual response rendering.
- Build versioned Agent Card artifacts and validate exact hosted bytes for unsigned Testnet registration.
- Require a pinned, active Testnet identity for automatic insurer protocol creation.

### Phase 03

- Add MSAL Browser Authorization Code with PKCE and fail-closed Microsoft Entra access-token validation with cached signing keys and server-managed identity mappings.
- Apply forced PostgreSQL row-level security to tenant stores and LangGraph checkpoints; separate runtime and migration roles and replace Compose trust TCP authentication with SCRAM and peer socket authentication.
- Add a Managed Identity-backed Key Vault resolver, production configuration checks, API security headers, and opt-in content-free OpenTelemetry/Application Insights export.
- Keep internal phase reports and plans out of new commits.
- Apply mandatory eligibility decisions before automated calculation.
- Check calculation citations against retrieved evidence and ground follow-up replies.
- Add a read-only Concordium Testnet Registry MCP client with a live smoke command.

### Phase 02

- Validated direct Gemini chat and embeddings with synthetic text and removed the original gateway aliases.
- Added an independent two-document demonstration corpus and plain-text policy input.
- Prepared the local Git foundation and the Testnet-first implementation plan.

### Phase 01

- Added authorization and integrity checks before using a policy corpus with a model provider.
- Added corpus version and provider identity to index metadata.
- Bounded model retries and sanitized workflow failure logs.
- Added local evidence and provider-contract tests and documented the hackathon roadmap.

## Phase 00

- Replaced training assets with synthetic scenarios and an evaluation CLI.
- Documented upstream provenance and isolated local corpus and index files.
