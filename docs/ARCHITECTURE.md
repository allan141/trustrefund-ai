# Architecture

FastAPI accepts Portuguese chat and attachment payloads behind tenant-scoped authorization. LangGraph coordinates triage, document extraction, policy retrieval, and deterministic reimbursement calculation or escalation. The original HTTP and MCP field names and reimbursement rules remain intact.

| Component | Role | Status |
| --- | --- | --- |
| PostgreSQL + Alembic | Shared persistence for credentials, tenant quotas, approvals, workspace snapshots, audit, simulated commerce, sessions, and LangGraph checkpoints | Implemented; Compose runtime and managed cloud deployment require environment validation |
| SQLite | Isolated local/test adapter and read-only migration source | Supported for local processes; not a distributed production store |
| Gemini Developer API | Chat, structured extraction, policy reasoning, embeddings and evaluation judge | Real external integration; opt-in validation, synthetic content only |
| LlamaIndex and BM25 | Dense and lexical search fused by reciprocal rank fusion and reranked deterministically | Local runtime; authorized production-size rebuild pending |
| Insurer MCP | Eligibility, claim history and approved protocol operations | Private local simulator |
| Concordium | Agent trust and cryptographic audit | Token 1532 and synthetic audit proof on Testnet; no automatic signing |
| Dashboard and x402 | Demonstration and optional settlement | Dashboard integrated; x402 remains local simulation |

The initial cloud topology serves React and FastAPI within one Azure Container App ingress. Azure Static Web Apps is deferred. Azure Database for PostgreSQL Flexible Server is planned as the shared database. No cloud services are created by the Phase 02 implementation.

PostgreSQL uses versioned Alembic migrations. Deployment applies schema changes as a one-shot job before API instances start; readiness fails closed when schema or the async LangGraph checkpointer is unavailable. Connection pools are bounded per process. Tenant keys and constraints complement authorization filters. See [PostgreSQL operations](POSTGRESQL_OPERATIONS.md) for local setup, safe SQLite migration, backup, restore, and rollout procedures.

The index and corpus are mounted separately. Runtime validates the provider, model, dimensions, document hashes and corpus version before enabling retrieval. Model-proposed citation identifiers are checked against retrieved text. This validates textual support for an identifier; semantic entailment and effective-date accuracy require benchmark evidence.

See the [security architecture](SECURITY_ARCHITECTURE.md) and [cryptographic audit trail](CRYPTOGRAPHIC_AUDIT.md) for access boundaries, storage and approval workflows.
