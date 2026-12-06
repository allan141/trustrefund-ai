# PostgreSQL Operations

## Scope and topology

PostgreSQL is the shared persistence target for cloud deployments. Local development can keep using the isolated SQLite adapter by omitting `TRUSTREFUND_DATABASE_URL`; the Compose stack uses PostgreSQL 16. The initial Azure design places the React dashboard and FastAPI API behind one Azure Container App ingress, with separately scaled containers in that app. Azure Static Web Apps is deferred. PostgreSQL Flexible Server is the only planned shared application database. No Azure resource is provisioned by this repository stage.

The PostgreSQL schema is managed by Alembic. Apply `python -m app.tools.init_database` as a one-shot deployment job before API instances start. Revision `20261204_0003` requires a random URL-safe `TRUSTREFUND_RLS_CONTEXT_SECRET` (at least 43 characters), stores a protected verification key, and installs HMAC-authenticated RLS context functions. Do not emit this key-bearing revision as offline SQL. The API refuses readiness when the schema revision is missing or differs from `TRUSTREFUND_SCHEMA_REVISION`, or when the key is absent or malformed. API startup does not run DDL. `AsyncPostgresSaver` stores LangGraph checkpoints in the same PostgreSQL service; its schema setup is performed by the migration job. The default serializer disables pickle fallback.

Shared tables cover tenant principals and credential fingerprints, quotas, approvals, workspace snapshots, session registry, audit records, simulated commerce quotes, Entra identity mappings, and LangGraph checkpoints. Forced row-level security applies to tenant-owned records. The runtime role has neither table ownership nor `BYPASSRLS`; the migration role is separate and has `BYPASSRLS` only for controlled schema work. Readiness fails if expected policies are absent or the runtime role is privileged. The app context is set per connection lease and cleared before pool return. Do not use SQLite fallback in a distributed deployment.

## Local setup

1. Copy `.env.example` to `.env`, replace all three PostgreSQL password placeholders with different 32+ character URL-safe random values, generate a separate URL-safe RLS context key with at least 43 characters, and set a free-tier Gemini key only if using model-backed operations. The example values are not usable credentials. Compose defaults to local `demo_corpus` and `storage-demo` paths, mounted read-only, but the public checkout does not include either directory. Supply an independently authored or rights-cleared corpus and matching index locally; build it only after confirming permission to send every source document to Gemini. The original `kb/` and `storage/` are not mounted by default.
2. For a new empty volume, Compose initializes host connections with SCRAM-SHA-256 and local sockets with peer authentication. For an existing volume, preserve it and use the non-destructive transition below before starting app containers. Build the shared API/migration image and run the one-shot role/schema setup with `docker compose build agent` followed by `docker compose up database migrate`. The migration job uses an admin URL only to create/rotate separated roles and install `pgcrypto`, then uses the restricted migration URL for Alembic and LangGraph schema setup.
3. Start the local app with `docker compose up agent mcp dashboard`. The browser dashboard is at `http://localhost:8080`, the API at `http://localhost:8000`, and local PostgreSQL is configured on loopback port `5433`.
4. To verify shared app processes, use `docker compose --profile distributed-test up --no-build agent-second` after the normal stack is ready. Both API containers use the same image and database. Stop the second container after the check on memory-constrained machines.

For a native Windows API run against PostgreSQL, start it with `python -m app.tools.serve`. Psycopg's asynchronous driver requires a selector event loop on Windows; this launcher selects one before Uvicorn creates the server loop. The Compose images run Linux, which uses a supported default event loop.

Compose binds PostgreSQL only to loopback, uses SCRAM for all TCP connections, and peer auth for the container-local admin socket. Cloud connections must use TLS with `sslmode=verify-full`, an explicit trusted CA certificate, a secret supplied through the approved runtime secret mechanism, and bounded pools coordinated with the database connection quota. CORS defaults to empty; production requires exact trusted HTTPS origins. Model and MCP request timeouts are independently configurable through `TRUSTREFUND_GEMINI_TIMEOUT_SECONDS` and `TRUSTREFUND_MCP_TIMEOUT_SECONDS`.

### Existing Compose volume transition

The official PostgreSQL image does not update role passwords or rewrite authentication in an already initialized data directory when environment variables change. Keep the named volume. Create the URL-safe secrets in `.env`, start only the database service, and connect through its peer-authenticated local socket as the matching container OS user. In a private PowerShell terminal:

```powershell
docker compose up -d database
docker compose exec --user postgres database psql -U postgres -d trustrefund
```

At the `psql` prompt, run `\password postgres` and enter the administrator password twice without putting it in command history; exit with `\q`. Then run `docker compose run --rm migrate`. The migration job updates the existing role password, creates/rotates runtime and migration roles, transfers existing public-table ownership to the migrator, applies Alembic and checkpoint RLS, and grants the runtime role minimum DML permissions. It does not drop the database, recreate the volume, truncate tables, or migrate/delete source files. Back up the database first and verify row counts and audit proofs after this schema/role change. The Compose database health check uses the same local peer-authenticated account.

For Azure Database for PostgreSQL Flexible Server, allowlist `pgcrypto` using the `azure.extensions` server parameter and test bootstrap role permissions and selected server version before provisioning. Current Azure guidance identifies PostgreSQL 16+ for creating non-administrator `BYPASSRLS` roles; that cloud privilege path has not been exercised here. Do not use the local role bootstrap as an unreviewed cloud migration.

## SQLite migration without modifying source data

The migration command snapshots only explicitly supplied SQLite paths, including present WAL/SHM sidecars, into a temporary directory and reads snapshots read-only. It hashes sources before and after collection, refuses to run unless operators confirm all writers are stopped, and defaults to dry-run. It never deletes or updates the source database. The utility imports only the application tables present in the Alembic schema; RAG corpora, derived indexes, credentials/secrets, identity artifacts, and checkpoint state from the old in-memory saver are not migrated. Audit rows are associated with the tenant named by their isolated database filename and checked against the event timestamp. Review the dry-run counts and backup before using `--apply`.

```powershell
$env:TRUSTREFUND_MIGRATION_DATABASE_URL = 'postgresql+psycopg://trustrefund_migrator:...'
python -m app.tools.migrate_sqlite --security-db security-local/access.sqlite3 --payments-db payments-local/quotes.sqlite3 --audit-directory audit-local/tenants --confirm-writers-stopped
# After reviewing counts and separately backing up PostgreSQL:
python -m app.tools.migrate_sqlite --security-db security-local/access.sqlite3 --payments-db payments-local/quotes.sqlite3 --audit-directory audit-local/tenants --confirm-writers-stopped --apply
```

Use a private terminal for connection strings. Do not paste secrets into source control, issue text, or shell history. Validate imported counts, tenant boundaries, audit proofs, and application behavior before switching traffic. Treat any conflict as a stop condition; the importer is idempotent only for byte-for-byte equivalent primary-key rows and fails on conflicts.

The previous `InMemorySaver` did not provide exportable durable checkpoints. Existing conversations held only in process memory are not recoverable after process exit and cannot be migrated. New PostgreSQL checkpoints persist across API restarts and can be resumed by the matching tenant, subject, and session ID.

## Backup and restore

Backups belong outside the repository and should use encrypted storage with access logging and retention controls. For local development, create a custom-format dump:

```powershell
pg_dump --format=custom --no-owner --file=trustrefund-backup.dump 'postgresql://postgres@127.0.0.1:5433/trustrefund?sslmode=disable'
pg_restore --list trustrefund-backup.dump
```

Restore into a fresh, empty database after checking the target name and contents:

```powershell
createdb -h 127.0.0.1 -p 5433 -U postgres trustrefund_restore
pg_restore --exit-on-error --no-owner --dbname='postgresql://postgres@127.0.0.1:5433/trustrefund_restore?sslmode=disable' trustrefund-backup.dump
```

For managed PostgreSQL, use the service's supported encrypted automated backup and point-in-time restore controls if included in the approved SKU and budget. Define RPO/RTO and retention before production use. Run a restore drill in an isolated database and verify migration revision, row counts, tenant ownership, checkpointer recovery, and audit proof integrity before directing traffic. A stale SQLite database is not a safe fallback after PostgreSQL has accepted writes.

## Health and rollout

`GET /health/live` reports process liveness and does not require downstream services. `GET /health/ready` returns 200 only after the database schema and checkpoint service are ready; otherwise it returns 503. The original `GET /health` contract remains available. Deploy a backward-compatible schema first, then application containers, then contract destructive schema changes only in a separately reviewed release. Limit replicas and workers to the product of each process pool size and PostgreSQL's connection allowance.

## Verification boundaries

Unit tests run against isolated SQLite and synthetic fixtures without calling Gemini, Concordium, or external MCP services. PostgreSQL integration tests are opt-in through `TRUSTREFUND_TEST_DATABASE_URL` and require a disposable, migrated PostgreSQL database. Keep synthetic RAG corpus, live provider calls, Testnet lookups, and simulated x402 outcomes distinct in reports. This document describes a local implementation and deployment preparation; it does not claim a completed Azure deployment or production restore drill.
