# TrustRefund AI

TrustRefund AI is a Portuguese-language healthcare reimbursement assistant. FastAPI exposes conversational endpoints, and LangGraph coordinates triage, document processing, policy retrieval, deterministic calculations, and referral for human review. Retrieval combines LlamaIndex vectors, BM25, reciprocal rank fusion, and deterministic reranking.

## Dashboard Preview

<p align="center">
  <img src="docs/images/dashboard.png" alt="TrustRefund AI Overview dashboard in dark mode with synthetic demonstration data" width="100%">
</p>
<p align="center"><em>Overview dashboard with synthetic demonstration data.</em></p>

## Local development

Use Python 3.11 and Docker Compose. Copy `.env.example` to `.env` and set `GEMINI_API_KEY` from a free-tier Gemini project. This key is accepted only for Google's official endpoint. Build an authorized index before starting the agent. [Google Gemini API documentation](https://ai.google.dev/gemini-api/docs)

```shell
python -m pip install -r requirements.txt
python -m app.llm
```

After configuring the corpus and index below, run `docker compose up --build`. The local API is on port 8000. The simulator listens on port 9000 inside the Compose network and requires a private service credential. Compose mounts the corpus and index read-only. Standalone containers need equivalent mounts at `/srv/kb` and `/srv/storage`. For the limited Phase 02 demonstration, use `demo_corpus` and `storage-demo` with the authorized hashes and set `TRUSTREFUND_REFERENCE_DATE=2026-05-20`. The demo supports the consultation scenario.

Provision scoped local credentials using the [security architecture](docs/SECURITY_ARCHITECTURE.md) before calling protected endpoints. See the [cryptographic audit trail](docs/CRYPTOGRAPHIC_AUDIT.md) for the audit API and synthetic Concordium Testnet demonstration, and [payments](docs/PAYMENTS.md) for the optional agent-to-agent simulation.

The [dashboard](docs/DASHBOARD.md) runs on loopback port 5173 in development or port 8080 with Compose.

The [quality and observability guide](docs/QUALITY_AND_OBSERVABILITY.md) covers the synthetic benchmark, correlation IDs and GCP prerequisites.

- `GET /health` checks that the API process can accept requests.
- `POST /chat` accepts `session_id`, `mensagem`, and an optional `anexo` with `filename`, `mime_type`, and `base64`.
- `POST /reset` clears all local chat sessions. The evaluator uses fresh session IDs.

The original Portuguese wire fields, decision values, policy references, and user-facing text remain part of the API and MCP contracts.

## Evaluation

The scenarios and PDFs under `scenarios/` and `fixtures/` are original synthetic data. The simulator reads that registry and has in-memory protocol state. Gemini is a real external service. No production insurer is bundled.

The scenarios are based on May 20, 2026. Set `TRUSTREFUND_REFERENCE_DATE=2026-05-20` in the Compose environment or `.env` before starting the evaluation stack. Leave it unset for normal operation. Review [scenario coverage](scenarios/README.md) and [asset provenance](PROVENANCE.md) before supplying any other data.

```shell
python -m evaluation --output evaluation-results.json
python -m evaluation --scripted --objective-only --scenario attachment_before_identification
```

By default, the evaluator uses a simulated beneficiary and a model judge. Use `--scripted` to replay fixed messages and `--objective-only` with it to bypass the judge. Objective-only scores cover response presence, repeated text, privacy checks, and structured outcome checks. The modes produce different measurements. Full scores retain the 70% turn / 30% outcome weighting. Objective privacy failures score zero. Exit codes are 0 for a passing suite, 1 for a score or privacy failure, and 2 for setup or execution failures. A run with an incomplete scenario reports a null aggregate score.

## Knowledge base and index

SaúdeMais represents a fictional insurer. The original corpus and derived index stay local while redistribution rights are unconfirmed. Compose defaults to the independent synthetic `demo_corpus` and its matching `storage-demo` index, mounted read-only. Direct Gemini defaults to `gemini-embedding-001` and requires a versioned rebuild from an authorized corpus. Rebuild when changing corpus, provider, model, dimensions, or chunking. See [provenance and rebuild requirements](PROVENANCE.md).

```shell
python -m ingest.build --knowledge-base kb --authorization kb/.authorization.json --output storage-candidate
```

Keep the approval record in the corpus directory. To use another authorized corpus, set `TRUSTREFUND_KNOWLEDGE_DIRECTORY` and `TRUSTREFUND_INDEX_DIRECTORY` to a matching pair in the Compose environment. For a native launch, use `TRUSTREFUND_RUNTIME_INDEX_DIRECTORY` and, when needed, `TRUSTREFUND_RUNTIME_KNOWLEDGE_DIRECTORY`. Ingestion sends policy text for embeddings, and policy reasoning can send retrieved passages to the provider. The local index retains extracted text. Compose does not mount or send the original `kb/` corpus or `storage/` index unless explicitly selected.

See [architecture](docs/ARCHITECTURE.md), [validation baseline](docs/BASELINE.md), [security](SECURITY.md), and [hackathon preparation](docs/HACKATHON_REQUIREMENTS.md).

See the [MCP simulator configuration](mcp/README.md) for direct operation.

## Local checks

See the [Testnet identity workflow](docs/CONCORDIUM_IDENTITY.md) for versioned Agent Cards, unsigned registration, external wallet approval and deployment trust pins.

Run `python -m app.tools.concordium_registry` to check the official read-only Testnet registry, its pinned CIS-8004 contract, and public lookup behavior. The smoke test uses a public token as a connectivity check. It does not establish a TrustRefund AI registration.

Run the Python unit suite with `.venv/Scripts/python -m pytest -q` on Windows or `.venv/bin/python -m pytest -q` on Linux. It uses synthetic fixtures and does not send requests to Gemini. Validate the Compose file with `docker compose config --quiet` before starting containers.

## PostgreSQL and Compose

PostgreSQL is the shared target for cloud persistence. SQLite remains an isolated unit-test/local adapter. For Compose, copy `.env.example` to `.env`, replace its three local database password placeholders with unique random URL-safe values, generate a separate URL-safe `TRUSTREFUND_RLS_CONTEXT_SECRET` with at least 43 characters, then follow the safe existing-volume transition in [PostgreSQL operations](docs/POSTGRESQL_OPERATIONS.md) before starting services. The initial Azure topology keeps dashboard and API in one Container App; Static Web Apps is deferred. See [Enterprise identity, secrets, and observability](docs/IDENTITY_KEY_VAULT_OBSERVABILITY.md) for Entra/MSAL, signed RLS, Key Vault, and Application Insights setup and validation boundaries.

The Compose `migrate` one-shot job bootstraps separate roles and applies the schema before the API starts. The API does not auto-run migrations. For a manual controlled migration, set `TRUSTREFUND_MIGRATION_DATABASE_URL` in a private operator environment and run `python -m app.tools.init_database`. PostgreSQL and RLS integration tests require dedicated disposable URLs and are skipped otherwise. The existing SQLite state is never modified by the migration utility. No data is migrated automatically.
