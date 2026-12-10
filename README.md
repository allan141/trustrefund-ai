<p align="center">
  <img src="docs/images/trustrefund-banner.svg" alt="TrustRefund AI — Verified Agents. Transparent Decisions. Accountable Automation." width="100%">
</p>

<p align="center">
  <strong>Verified Agents. Transparent Decisions. Accountable Automation.</strong><br>
  A Portuguese-language reimbursement decision-support prototype built with hybrid RAG, deterministic rules, human review, and a verifiable Concordium Testnet identity.
</p>

<p align="center">
  <a href="https://github.com/allan141/trustrefund-ai/actions/workflows/ci.yml?query=branch%3Amain"><img src="https://github.com/allan141/trustrefund-ai/actions/workflows/ci.yml/badge.svg?branch=main" alt="Live status of TrustRefund CI on main"></a>
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" alt="Python 3.11">
  <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 16">
  <img src="https://img.shields.io/badge/Concordium-Testnet-4B6BFB" alt="Concordium Testnet">
  <img src="https://img.shields.io/badge/x402-local%20simulation-777777" alt="x402 local simulation only">
</p>

## Video demonstration

<p align="center">
  <a href="https://drive.google.com/file/d/1dVSRl8PcbHcRHAxY5VkRK3_H79N07zNW/view?usp=sharing">
    <img src="docs/images/demo-thumbnail-v2.jpg" alt="Watch the TrustRefund AI V2 demonstration on Google Drive" width="80%">
  </a><br>
  <em>Watch the 2:51 English-language walkthrough. The video contains authenticated local dashboard footage and synthetic data; historic API and Concordium evidence are identified as such.</em>
</p>

## Product

TrustRefund AI helps an operator organize a reimbursement request, retrieve policy evidence, apply deterministic eligibility and calculation rules, and route the case to an independent human reviewer. It is a prototype for decision support, not an insurer, clinician, legal adviser, or autonomous approval service.

The user-facing conversation and HTTP/MCP wire contracts remain in Portuguese. This repository, its public technical documentation, and the video narration use English. Test and demo identities, beneficiary records, policies, receipts, and scenarios are synthetic.

### Demonstration screens

These are real captures of the local dashboard using its synthetic demonstration workspace. They are not screenshots of a production deployment. The AI Assistant is part of the application; a separate assistant screenshot was not included in this video capture set.

<details>
<summary>Overview, claims, approvals, audit, Concordium identity, and simulated commerce</summary>

| Overview | Claims management | Human approvals |
| --- | --- | --- |
| ![Overview dashboard with synthetic indicators](docs/images/dashboard-overview-v2.jpg) | ![Claims list with synthetic claims](docs/images/claims-management-v2.jpg) | ![Approval queue from the synthetic workspace](docs/images/approvals-v2.jpg) |

| Audit trail | Concordium agent identity | x402 simulation |
| --- | --- | --- |
| ![Audit trail screen](docs/images/audit-trail-v2.jpg) | ![Agent identity screen for Concordium Testnet token 1532](docs/images/agent-identity-v2.jpg) | ![Commerce screen explicitly labeled as a local simulation](docs/images/agent-commerce-v2.jpg) |

</details>

## How it works

The FastAPI backend coordinates a LangGraph workflow. The RAG path combines vector retrieval, BM25, reciprocal-rank fusion, and deterministic reranking. The insurer MCP simulator supplies synthetic protocol data; deterministic backend rules calculate outcomes and route eligible cases to a different human approver. PostgreSQL 16 stores tenant-scoped state and LangGraph checkpoints with separate runtime and migration roles and forced row-level security. The React/TypeScript dashboard and API are intended to share a single ingress.

```mermaid
flowchart LR
    User[Requester or operator] --> UI[React and TypeScript dashboard]
    UI --> API[FastAPI API and authorization]
    API --> Graph[LangGraph supervisor]
    Graph --> Triage[Triage and document processing]
    Graph --> RAG[Hybrid policy retrieval]
    RAG --> Vec[Versioned vector index]
    RAG --> BM25[BM25 and rank fusion]
    Graph --> Rules[Deterministic eligibility and calculation]
    Graph --> MCP[Private synthetic insurer MCP]
    API --> PG[(PostgreSQL 16 and forced RLS)]
    Graph --> Review[Independent human approval]
    API --> Audit[Versioned private audit event]
    Audit --> Concordium[Owner-signed Concordium Testnet commitment]
    API --> Gemini[Google Gemini API, configured by operator]
```

### Reimbursement flow

```mermaid
sequenceDiagram
    actor Requester
    participant Dashboard
    participant API as FastAPI and LangGraph
    participant RAG as Hybrid RAG
    participant MCP as Synthetic insurer MCP
    participant Rules as Deterministic rules
    actor Approver as Independent human approver
    participant Audit as Private audit store

    Requester->>Dashboard: Describe a synthetic claim and attach evidence
    Dashboard->>API: Authenticated, tenant-scoped request
    API->>MCP: Resolve authorized synthetic beneficiary or claim data
    API->>RAG: Retrieve applicable policy passages
    RAG-->>API: Ranked sources with citations
    API->>Rules: Evaluate eligibility and compute any amount
    Rules-->>API: Deterministic result and explanation inputs
    API->>Audit: Persist sanitized, versioned event
    API-->>Dashboard: Decision support with cited evidence
    Dashboard-->>Requester: Display result and next steps
    opt Human review is required
        Dashboard->>Approver: Present approval task to an authorized separate user
        Approver->>API: Approve or reject under backend authorization
        API->>Audit: Record the review outcome
    end
```

The LLM does not grant authorization, override deterministic reimbursement rules, or sign blockchain transactions. A blockchain commitment, when used, contains a salted cryptographic commitment only; the full event and opening stay off chain.

## Concordium identity and audit evidence

The agent is registered as **CIS-8004 token 1532 on Concordium Testnet**, contract instance `12802,0`. Its public identity is separate from beneficiary login, employee authentication, and organization authorization.

- [Public Agent Card](https://trustrefund-identity.allancavalcante141.workers.dev/badge-v1/agent-card.json) — 2,543 bytes; recorded SHA-256: `720bb41f7f40cbe513394ea746668e756c259d588bd9bb1c73b0c545fb5c4212`.
- [Official Verified by Concordium badge verifier](https://agent-registry-mcp.concordium.com/v1/check-badge/JyP9YeEngjHhvMPUu2xn9?network=testnet).
- [CIS-8004 registration receipt](https://ccdexplorer.io/testnet/transaction/11db2d1fb5f67a3f209cb93b63215c68770dc633f17308adb302576f9b61764d) and [Agent Card URI update receipt](https://ccdexplorer.io/testnet/transaction/2a6758c59ac6d3c68b861abe33c197a2d3f55cbfef7523273a8ca11718421fdc).
- The application implements read-only checks through the [official Concordium Agent Registry MCP server](https://agent-registry-mcp.concordium.com/mcp). Registry lookups are distinct from beneficiary authentication; registration and card changes required owner-signed wallet transactions.
- A historic owner-signed [RegisterData Testnet receipt](https://ccdexplorer.io/testnet/transaction/f851f5713f4d9855b09091d44119e54499d1c9ceffef45b752a8c5c66d81b73c) anchors one synthetic audit commitment. The private audit event and opening are not published.

These are public Testnet records, not Mainnet deployment. The links identify historical transactions; they do not mean that a new transaction was created for this release or that every runtime operation is on chain. The current verifier and card were read-only checked during documentation preparation on 2026-12-09; the source evidence and limitations are documented in [Concordium identity](docs/CONCORDIUM_IDENTITY.md) and [cryptographic audit](docs/CRYPTOGRAPHIC_AUDIT.md).

### What is and is not integrated

| Capability | Status |
| --- | --- |
| CIS-8004 Agent Registry identity and token 1532 | Registered on Testnet; public receipts linked above |
| Verified by Concordium badge | Public card and official Testnet verifier linked above |
| Concordium Agent Registry MCP | Read-only client implemented; integrated protocol smoke passed in the latest recorded CI run |
| Cryptographic audit commitment | One historical owner-signed Testnet `RegisterData` proof; event contents remain private |
| x402 | Local HTTP 402 envelope and receipt simulation; **no wallet, facilitator, payment, settlement, or on-chain transfer** |
| Concordium Mainnet, Concordium ID/Verify and Access, PLTs, sponsored transactions | Not implemented or claimed |

## Validation status

The public `main` baseline `08ee71ac2887c834eb15a730ef1cf958d13f7b99` had a failed container scan in [run 48432105254](https://github.com/allan141/trustrefund-ai/actions/runs/48432105254). The remediation branch's full public pull-request workflow, [run 48457851273](https://github.com/allan141/trustrefund-ai/actions/runs/48457851273), passed all four jobs. The badge above remains the live status for `main`; check the post-merge `main` workflow before treating the container-security gate as complete.

| Check | Candidate evidence |
| --- | --- |
| Python suite | 72 passed, 6 skipped, 27 subtests passed (local Docker test image) |
| PostgreSQL/RLS | 6 passed against a new disposable PostgreSQL 16 database after all three Alembic revisions |
| Distributed Compose | Two agents returned HTTP 200 for liveness/readiness, connected to shared PostgreSQL, and independently loaded the one-document synthetic RAG index |
| MCP and RAG | Authenticated streamable-HTTP MCP call passed; synthetic hybrid retrieval returned the expected receipt passage without a Gemini secret |
| Backup/restore | Synthetic custom-format dump restored to a separate database at revision `20261204_0003` |
| Container images | Local Trivy 0.77.0 scan of agent, MCP, dashboard, PostgreSQL, and integration-test images: 0 HIGH, 0 CRITICAL, 0 secret detections |
| GitHub Actions | PR run 48457851273: all four jobs passed. The post-merge `main` run is a separate acceptance check; the badge above tracks it. |

See [container security remediation](docs/security/SECURITY_REMEDIATION.md) for the root-cause matrix, image changes, exact local evidence, and remaining CI gate. These synthetic checks validate artifact loading and interfaces, not Gemini model availability or production RAG quality. The Playwright browser fixture, deterministic CI embeddings, public Concordium chain records, and historical live Gemini validation remain distinct evidence types. The earlier BRL 120.00 synthetic example and its policy citations, independent approval, and audit were demonstrated in prior runs; they were not re-executed for this container change. See [the V2 submission summary](docs/HACKATHON_SUBMISSION.md) for the video evidence boundaries.

## Run locally

Use Python 3.11 and Docker Compose. A fresh checkout does **not** contain a policy corpus or a model-backed RAG index. The legacy SaúdeMais material and derived index remain excluded pending redistribution and processing rights confirmation. Supply a separately authored synthetic corpus or another corpus with documented rights. Index creation sends text to Google; use the free-tier Gemini project only after confirming processing authorization.

1. Copy `.env.example` to `.env` and configure a free-tier `GEMINI_API_KEY` for Google's official Gemini endpoint.
2. Install Python dependencies with `python -m pip install -r requirements.txt`.
3. Prepare a local corpus and authorization record; build its index using `python -m ingest.build --knowledge-base ./authorized-corpus --authorization ./authorized-corpus/.authorization.json --output ./authorized-index`.
4. Set `TRUSTREFUND_KNOWLEDGE_DIRECTORY=./authorized-corpus` and `TRUSTREFUND_INDEX_DIRECTORY=./authorized-index` in the ignored `.env`; mount both read-only.
5. Follow the safe PostgreSQL initialization procedure in [PostgreSQL operations](docs/POSTGRESQL_OPERATIONS.md), provision scoped local identities as in [security architecture](docs/SECURITY_ARCHITECTURE.md), then validate and start Compose with `docker compose config --quiet` and `docker compose up`.

The index manifest pins corpus hashes, provider, embedding model, dimensions and chunking. Rebuild after changing those inputs. Never process material without authorization. For evaluation, scenarios and PDFs under `scenarios/` and `fixtures/` are synthetic; see [evaluation instructions](docs/QUALITY_AND_OBSERVABILITY.md). The CI-only deterministic embedding backend is explicitly restricted to test mode and is not a Gemini substitute.

### PostgreSQL, credentials, and Compose

For Compose, copy `.env.example` to `.env`; set unique random URL-safe values for the PostgreSQL administrator, migration, and application passwords, and generate a separate URL-safe `TRUSTREFUND_RLS_CONTEXT_SECRET` with at least 43 characters. Keep `.env` local and ignored. Follow the safe existing-volume transition in [PostgreSQL operations](docs/POSTGRESQL_OPERATIONS.md) before starting services. The Compose `migrate` one-shot job creates separate roles and applies the schema; the API does not run migrations automatically. For a controlled manual migration, set `TRUSTREFUND_MIGRATION_DATABASE_URL` only in the private operator environment and run `python -m app.tools.init_database`. The utility does not modify SQLite state, and there is no automatic data migration. PostgreSQL/RLS integration tests require dedicated disposable database URLs and are skipped when they are not configured.

Validate the Compose configuration before launching it:

```shell
docker compose config --quiet
docker compose up
```

### API, dashboard, MCP, and evaluation

- `GET /health` and `GET /health/live` expose liveness; `GET /health/ready` checks readiness dependencies.
- `POST /chat` accepts `session_id`, `mensagem`, and an optional `anexo` with `filename`, `mime_type`, and `base64`. Portuguese field names and response values are part of the existing HTTP/MCP contract.
- `POST /reset` clears local chat sessions; the evaluator uses fresh session IDs.
- The dashboard is served on loopback port `5173` in frontend development and port `8080` with Compose. See [dashboard operations](docs/DASHBOARD.md).
- See the [insurer MCP simulator guide](mcp/README.md) for its development configuration.
- Run the official Concordium Testnet registry read check with `python -m app.tools.concordium_registry`. It checks the pinned CIS-8004 contract and public lookup behavior; a public token used by a connectivity check does not establish the TrustRefund registration.

The synthetic scenarios use reference date 2026-05-20. Set `TRUSTREFUND_REFERENCE_DATE=2026-05-20` only for that evaluation stack; leave it unset during normal operation. Review [scenario coverage](scenarios/README.md) before running:

```shell
python -m evaluation --output evaluation-results.json
python -m evaluation --scripted --objective-only --scenario attachment_before_identification
```

By default the evaluator uses a simulated beneficiary and model judge. `--scripted --objective-only` replays fixed messages without the judge. Those modes produce different measurements. Full scores weight turn quality at 70% and outcomes at 30%; objective privacy failures score zero. Exit codes are 0 for a passing suite, 1 for a score/privacy failure, and 2 for setup/execution failure. An incomplete scenario has a null aggregate score.

Useful references: [Architecture](docs/ARCHITECTURE.md) · [Dashboard](docs/DASHBOARD.md) · [Demo runbook](docs/DEMO_RUNBOOK.md) · [PostgreSQL operations](docs/POSTGRESQL_OPERATIONS.md) · [Security architecture](docs/SECURITY_ARCHITECTURE.md) · [Cryptographic audit trail](docs/CRYPTOGRAPHIC_AUDIT.md) · [Payments](docs/PAYMENTS.md) · [Provenance](PROVENANCE.md).

## Hackathon submission

**Concordium Trusted Agents Hackathon — Encode Club · Submitted 2026-12-09.** The project owner reported that the submission portal confirmed: “Success! Your submission has been saved.” This records submission only; no finalist, award, judging, or acceptance result is claimed. See [submission record and evidence](docs/HACKATHON_SUBMISSION.md) and [the preparation checklist](docs/HACKATHON_REQUIREMENTS.md).

## Limitations and production roadmap

This is a prototype. There is no Azure deployment, production service URL, authorized production corpus, real payment settlement, or Mainnet identity. The latest CI image scan remains a release-blocking security issue. Dependency and system-package review, integrated security validation, authorized corpus/index, cloud cost verification, regulatory review, and a user pilot remain open. The repository has no blanket project license; dependency license conditions apply, and the legacy corpus remains private pending rights confirmation. See [provenance](PROVENANCE.md), [security](SECURITY.md), and the [roadmap](ROADMAP.md).

The official hackathon submission is complete. Production readiness is not. No `v1.0.0` release is declared.
