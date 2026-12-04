# PostgreSQL migration and Phase 02 acceptance gates

## Migration goals

Move the application from single-process/local persistence to shared, durable PostgreSQL without changing the Portuguese HTTP/MCP contracts or reimbursement decisions. Keep the initial cutover limited to synthetic, rights-cleared data. Do not migrate uncertain policy documents/indexes or local identity/signing artifacts.

## Data inventory and target ownership

| Existing state | Current location | Target | Migration notes |
| --- | --- | --- | --- |
| LangGraph conversation checkpoints | Formerly `InMemorySaver` in each process | PostgreSQL-backed LangGraph checkpointer | Implemented with the official PostgreSQL saver, tenant/subject/session thread keys and controlled schema setup. Previously in-memory checkpoint data was not exportable and cannot be migrated. |
| Credential fingerprints, scopes, revocation, approval state, session and quota counters | Local security SQLite | PostgreSQL tables | Shared tenant-scoped tables and atomic quota/approval paths are implemented. SQLite snapshot import is explicit, idempotent and dry-run by default. |
| Claims/workspace data | Local security SQLite | PostgreSQL tables | Tenant-scoped workspace snapshots and foreign keys are implemented. Only the explicit importer transfers existing rows; synthetic-only authorization is required before importing credentials or claims. |
| Audit events and chain receipts | Tenant-separated local SQLite files | PostgreSQL audit schema | Tenant-scoped PostgreSQL persistence is implemented. Snapshot import remains an operator-run dry run by default; verify each local proof and event digest before importing and preserve source DBs as private backups. |
| x402 demonstration records | Local payments SQLite | PostgreSQL simulation schema | Shared simulation state and tenant/subject/idempotency uniqueness are implemented. Never infer real settlement from a local receipt. |
| RAG index and source documents | Local files / ignored `kb/` and `storage/` | Approved synthetic index in image or separate approved object store | Do not migrate the original corpus until rights are confirmed. Rebuild from one named provider/model and source-hash manifest. |

## Migration strategy

1. **Inventory and schema design:** list every SQLite table, field, uniqueness rule, status transition and retention requirement. Mark sensitive fields and decide which records are not eligible for migration. Define tenant-aware PostgreSQL schema, migrations and indexes. Choose PostgreSQL `pgvector` only if the approved RAG index design needs database hosting; do not mix vector dimensions/models.
2. **Repository boundary:** introduce storage interfaces while keeping present behavior. Implement PostgreSQL repositories and the official LangGraph PostgreSQL checkpointer behind configuration. Local SQLite remains the development adapter. Keep Portuguese request and response structures unchanged.
3. **Concurrency correctness:** replace file-lock assumptions with database transactions, constraints and safe retry. Make credential rotation, quota updates, approvals, audit persistence and idempotent operations atomic. Use `SELECT ... FOR UPDATE`/unique constraints where suitable; do not use process memory for authoritative state. Avoid dual-write as the correctness strategy.
4. **Migration tooling:** provide a versioned, repeatable, dry-run migration utility. Back up SQLite using SQLite's online backup API (include committed WAL state), record source hashes and table counts, transform only approved records, and import with deterministic IDs. Never include database content or migration output in GitHub Actions artifacts or public logs.
5. **Verification rehearsal:** load only synthetic fixture databases, compare table counts and per-tenant counts, verify relationships and digests, run application contract tests against PostgreSQL, restart containers, and run at least two API replicas concurrently. Confirm a failure/restart does not lose a committed approval, session checkpoint or audit event.
6. **Cutover:** freeze writers, make a final backup, execute migrations/import, verify counts and representative proof/session reads, switch the database configuration and monitor. Do not run SQLite and PostgreSQL as simultaneous writers. Keep the SQLite backup encrypted and read-only for a defined rollback window.
7. **Rollback:** before new writes, revert configuration to the frozen SQLite snapshot. After PostgreSQL accepts writes, either restore from PostgreSQL backup or run a separately designed reverse migration; never silently fall back to stale SQLite. Document the operator and approval required for rollback.
8. **Operational readiness:** enable encrypted backups, point-in-time recovery if the chosen SKU supports it and budget permits, retention policy, restore drill, schema migration ownership, connection pooling and connection limits. Cap app replicas according to PostgreSQL connection capacity. Define maintenance and disaster recovery objectives before production data.

## Phase 02 implementation result

1. **Implemented:** PostgreSQL schema, Alembic migration, DB-API compatibility adapter and local SQLite fallback.
2. **Implemented:** shared LangGraph PostgreSQL checkpoint lifecycle, controlled schema initialization and tenant/subject/session thread keys.
3. **Implemented:** shared quota counters, session registry, approvals, workspace snapshots, audit and explicitly simulated commerce.
4. **Implemented:** safe, explicit SQLite source snapshots, dry-run migration and idempotent PostgreSQL import. Previous in-memory checkpoint contents cannot be exported.
5. **Implemented:** liveness/readiness endpoints, bounded Gemini/MCP timeouts, per-process DB pool limits, multi-container Compose, rootless app/MCP/frontend containers and one-shot migrations.
6. **Verified:** full unit suite (57 passed, 3 PostgreSQL integration tests skipped unless a dedicated DB URL is supplied), 3 PostgreSQL integration tests against a temporary cluster, Alembic setup, LangGraph checkpoint recovery, concurrent approval, tenant scoping, simulated payment idempotency, `pg_dump`/`pg_restore`, and restored Alembic revision.
7. **Verified:** Compose configuration, frontend lint/typecheck/build, Python and npm advisories. Docker runtime and two independent API processes remain unverified because Docker Desktop was unavailable.

Entra OIDC, Key Vault, GitHub Actions federation, Bicep, Application Insights export, image scanning/SBOM and Azure deployment are separate future work and are not included in this phase.

## Acceptance criteria and tests

Phase 02 validated the unit-level and temporary PostgreSQL acceptance items against synthetic data. Independent API processes, Compose runtime, live external providers, Azure configuration, and production operating practices remain future gates. The detailed execution report is retained locally and excluded from public publication.

### Functional and compatibility

- Existing reimbursement fixtures retain every expected decision and escalation; no business threshold changes solely to improve metrics.
- Existing Portuguese HTTP and MCP contract tests pass without undocumented breaking changes.
- Synthetic chat, hybrid retrieval, citations, MCP simulation, manual approval, Concordium Testnet verification, audit proof verification and simulated x402 continue to work.
- External failures are represented as unavailable/failed, not as verified or successful.

### Persistence and tenant security

- PostgreSQL migrations run from an empty database and are safe to re-run according to migration policy.
- Checkpoints survive app restart and can be resumed by the same tenant/subject/session only.
- Two or more API workers concurrently process sessions and quotas without cross-tenant reads, lost updates or duplicate approvals.
- Idempotency and approval consumption are transactionally unique; rollback/restart behavior is covered.
- Migration rehearsal proves eligible counts/relationships and validates imported audit digests; data excluded by policy is absent.

### Identity, secrets and networking

- JWT invalid issuer, audience, signature, algorithm, expiry, tenant and missing role/scope all fail closed.
- Entra login uses authorization code with PKCE; browser storage has no client secret or long-lived API credential.
- Runtime identities have least privilege; no public MCP or database ingress; Key Vault access denied to unrelated identities.
- OIDC deployment workflow only runs in the protected environment and has no static Azure secret.

### Resilience, performance and cost

- API cold-start, Gemini timeout, PostgreSQL restart, MCP unavailable, Concordium unavailable, rate-limit concurrency and graceful shutdown are measured with synthetic data.
- Load and soak tests define expected request/session volume, P95/P99 latencies, error rate, token volume, DB connections and log ingestion; thresholds are approved before running.
- Resource limits, replica maximum, request limits, model token budgets and telemetry retention are configured and verified.
- Current Azure calculator estimate for the exact region/SKUs is no more than US$45/month before provisioning, with forecast/actual budget notifications and owner Action Group configured or their unavailability documented.
- Post-credit path is explicit: owner-approved conversion with projected recurring cost under US$50, or export and teardown before credit expiry. No automatic plan conversion.

### Security, supply chain and operations

- `pip-audit`, Bandit, `npm audit`, frontend lint/typecheck/build, Python unit/integration tests and Playwright E2E run in CI; findings are triaged and recorded.
- Images run non-root, use controlled base image versions/digests, pass image scan, and have an SBOM.
- Logging canary tests prove prompts, synthetic document contents, tokens and credentials are not emitted.
- Backup restore and application rollback rehearsals pass. Operators have runbooks for cost alert, secret rotation, incident response, restore and shut-down.
- Public technical docs describe topology, data classes, threat model, cost assumptions, setup, tests and limits. Internal phase reports, source documents, local databases, credentials, evaluation outputs and identity artifacts remain excluded from publication.

## Phase 02 documents

Update the public `README.md`, `ROADMAP.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY_ARCHITECTURE.md`, `docs/QUALITY_AND_OBSERVABILITY.md`, and this Azure deployment folder only after implementation evidence exists. Keep `PHASE_02_REPORT.md` local and out of the commit. Do not describe a planned Azure component as deployed or a scan as passing until its command has actually completed.
