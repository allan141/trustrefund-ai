# TrustRefund AI

TrustRefund AI is a Portuguese-language healthcare reimbursement assistant. FastAPI exposes conversational endpoints, and LangGraph coordinates triage, document processing, policy retrieval, deterministic calculations, and referral for human review. Retrieval combines LlamaIndex vectors, BM25, reciprocal rank fusion, and deterministic reranking.

## Dashboard Preview

<p align="center">
  <img src="docs/images/dashboard.png" alt="TrustRefund AI Overview dashboard in dark mode with synthetic demonstration data" width="100%">
</p>
<p align="center"><em>Overview dashboard with synthetic demonstration data.</em></p>

## Product and architecture

The assistant helps an operator organize a reimbursement request, retrieve policy evidence, apply deterministic eligibility and calculation rules, and route cases for independent human review. It is a prototype and decision-support demonstration; it does not replace an insurer, clinician, legal adviser, or authorized reviewer.

The FastAPI service coordinates LangGraph components for triage, document extraction, hybrid retrieval, deterministic calculation, and review routing. Retrieval combines local vector search with BM25, reciprocal-rank fusion, and deterministic reranking. PostgreSQL 16 provides shared tenant-scoped state and LangGraph checkpoints; forced row-level security and separate runtime/migration roles are part of the database contract. The React/TypeScript dashboard and API are designed to share one Container Apps ingress. The insurer MCP server is an internal synthetic service.

The planned Azure deployment uses Container Apps Consumption, PostgreSQL Flexible Server, managed identities and Key Vault, ACR, Entra ID, Application Insights, Azure Monitor, and Bicep. No Azure resources or public application deployment have been created or validated. The exact total remains unverified against the $45 pre-provision approval ceiling. Do not treat the Bicep templates as a free preview.

### Implemented capabilities

- Portuguese reimbursement conversation and preserved Portuguese HTTP/MCP wire contracts.
- RAG pipeline with citations, deterministic reimbursement rules, synthetic insurer tools, and human approval paths.
- Individual scoped credentials and RBAC, tenant-scoped APIs, PostgreSQL RLS, idempotent records, and shared LangGraph checkpoints.
- Versioned cryptographic audit events with a verified Concordium Testnet commitment and current CIS-8004 identity (token `1532`).
- Testnet-only, read-only Concordium registry checks. Transaction signing remains a human wallet action.
- x402 HTTP challenge/receipt flow explicitly limited to a local simulation; no payment settlement occurs.
- Responsive dashboard with assistant, claims, approvals, audit, agent identity, simulated commerce, and access views.

The demo records, MCP beneficiary, and scenarios are synthetic. The SaúdeMais source corpus and its derived index are excluded from publication because redistribution authorization is unresolved. The tracked `demo_corpus/` is an independently authored synthetic example; any model-backed operation sends only that selected, authorized synthetic text to the configured provider. No patient data is included.

## Identity and verifiable audit

TrustRefund AI is registered on Concordium Testnet as CIS-8004 token `1532`. The [public Agent Card](https://trustrefund-identity.allancavalcante141.workers.dev/badge-v1/agent-card.json), [official badge verifier](https://agent-registry-mcp.concordium.com/v1/check-badge/JyP9YeEngjHhvMPUu2xn9?network=testnet), [registration transaction](https://ccdexplorer.io/testnet/transaction/11db2d1fb5f67a3f209cb93b63215c68770dc633f17308adb302576f9b61764d), and [Agent Card update transaction](https://ccdexplorer.io/testnet/transaction/2a6758c59ac6d3c68b861abe33c197a2d3f55cbfef7523273a8ca11718421fdc) are public Testnet evidence. The project has also verified an owner-signed `RegisterData` audit commitment; event content and opening remain private. See [identity evidence](docs/CONCORDIUM_IDENTITY.md) and [audit design and limitations](docs/CRYPTOGRAPHIC_AUDIT.md).

## Validation and release status

The latest local Python run after the final changes reported 71 passed, 6 skipped, 20 warnings, and 27 subtests passed; the opt-in PostgreSQL tests were skipped because no disposable PostgreSQL instance was available. The dashboard Playwright run reported 4 passed tests using a deterministic synthetic graph fixture. These results are separate from the new CI workflows and are not evidence of a live Gemini/RAG run, Compose integration, Azure deployment, or hospital readiness. The CI workflows have been added but have not run on GitHub. Review current workflow status before relying on these local results.

No public demo URL is available yet, and no `v1.0.0` release is claimed. Full Ruff cleanup, rights clearance for reused upstream code and the legacy corpus, Azure offer-specific cost verification, authorized Entra/OIDC setup, and live integrated deployment remain release gates. See [provenance](PROVENANCE.md), [security](SECURITY.md), the [demo runbook](docs/DEMO_RUNBOOK.md), and [Azure operations](docs/azure/operations.md).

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

SaúdeMais represents a fictional insurer. Its supplied corpus and derived index stay local while redistribution rights are unconfirmed. Compose defaults to the independent synthetic `demo_corpus` and its matching, ignored `storage-demo` index, mounted read-only. A fresh checkout must build that index before model-backed RAG is available. Direct Gemini defaults to `gemini-embedding-001` and requires a versioned rebuild from an authorized corpus. Rebuild when changing corpus, provider, model, dimensions, or chunking. See [provenance and rebuild requirements](PROVENANCE.md).

```shell
python -m ingest.build --knowledge-base demo_corpus --authorization demo_corpus/.authorization.json --output storage-demo
```

Keep the authorization record in the corpus directory; it is ignored by Git. The synthetic example is authorized for the project's free-tier Gemini validation. Ingestion sends its text to Google for embeddings, and policy reasoning can send retrieved passages to the provider. The index retains extracted text. To use another corpus, first verify processing rights, then set `TRUSTREFUND_KNOWLEDGE_DIRECTORY` and `TRUSTREFUND_INDEX_DIRECTORY` to a matching pair. The legacy `kb/` corpus and `storage/` index are not selected by the example command or default Compose settings.

See [architecture](docs/ARCHITECTURE.md), [validation baseline](docs/BASELINE.md), [security](SECURITY.md), and [hackathon preparation](docs/HACKATHON_REQUIREMENTS.md).

See the [MCP simulator configuration](mcp/README.md) for direct operation.

## Local checks

See the [Testnet identity workflow](docs/CONCORDIUM_IDENTITY.md) for versioned Agent Cards, unsigned registration, external wallet approval and deployment trust pins.

Run `python -m app.tools.concordium_registry` to check the official read-only Testnet registry, its pinned CIS-8004 contract, and public lookup behavior. The smoke test uses a public token as a connectivity check. It does not establish a TrustRefund AI registration.

Run the Python unit suite with `.venv/Scripts/python -m pytest -q` on Windows or `.venv/bin/python -m pytest -q` on Linux. It uses synthetic fixtures and does not send requests to Gemini. Validate the Compose file with `docker compose config --quiet` before starting containers.

## PostgreSQL and Compose

PostgreSQL is the shared target for cloud persistence. SQLite remains an isolated unit-test/local adapter. For Compose, copy `.env.example` to `.env`, replace its three local database password placeholders with unique random URL-safe values, generate a separate URL-safe `TRUSTREFUND_RLS_CONTEXT_SECRET` with at least 43 characters, then follow the safe existing-volume transition in [PostgreSQL operations](docs/POSTGRESQL_OPERATIONS.md) before starting services. The initial Azure topology keeps dashboard and API in one Container App; Static Web Apps is deferred. See [Enterprise identity, secrets, and observability](docs/IDENTITY_KEY_VAULT_OBSERVABILITY.md) for Entra/MSAL, signed RLS, Key Vault, and Application Insights setup and validation boundaries.

The Compose `migrate` one-shot job bootstraps separate roles and applies the schema before the API starts. The API does not auto-run migrations. For a manual controlled migration, set `TRUSTREFUND_MIGRATION_DATABASE_URL` in a private operator environment and run `python -m app.tools.init_database`. PostgreSQL and RLS integration tests require dedicated disposable URLs and are skipped otherwise. The existing SQLite state is never modified by the migration utility. No data is migrated automatically.
