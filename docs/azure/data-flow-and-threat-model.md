# Azure data flow and threat model

## Data classes

| Class | Examples | Phase 01 handling |
| --- | --- | --- |
| Public | Source code, public product docs, public Concordium Agent Card | May be hosted publicly after provenance/license review. |
| Synthetic application data | Fictional claim requests, synthetic approved policy corpus, demo sessions | Permitted for development and the first cloud demonstration. Mark it as synthetic in fixtures and UI. |
| Restricted operational data | Entra subject identifiers, organization/role mapping, approvals, audit commitments/openings, security events | Minimize and encrypt at rest/in transit. No cross-tenant access. Audit openings remain private. |
| Secrets | Gemini key, MCP service token, database credentials if password auth is unavoidable, signing material | Store only in Key Vault or external owner wallet. Never log, commit, bake into images or send to the browser. Application has no Concordium signing key. |
| Unapproved source material | Local SaúdeMais policy documents and indexes with unresolved redistribution/processing rights | Remain local. Do not upload to Azure, build images from them, or submit them to Gemini until exact processing and redistribution authorization is documented. |
| Personal/medical information | Real patient records, cards, clinical documents | Prohibited in this initial deployment and all phase tests. A separate privacy/legal approval is required before any future use. |

## Proposed flow

```mermaid
flowchart LR
  User[Browser user] -->|HTTPS, Entra OIDC| EDGE[Container Apps ingress: Nginx]
  EDGE -->|same Container App revision| SPA[Frontend container]
  EDGE -->|API proxy, bearer access token| API[FastAPI sidecar]
  API -->|Managed identity| KV[Key Vault]
  API -->|TLS, tenant-scoped transactions| PG[PostgreSQL Flexible Server]
  API -->|Private service call| MCP[Container Apps: MCP simulator]
  API -->|Synthetic prompt/query only| Gemini[Gemini API]
  API -->|Public read-only Testnet requests| CCD[Concordium Testnet]
  API -->|Content-free telemetry| AI[Application Insights / Monitor]
  GH[GitHub Actions] -->|OIDC, short-lived deployment token| ACR[Container Registry]
  ACR -->|Image pull via managed identity| API
```

The initial deployment hosts frontend and backend in one Azure Container App resource. Nginx is the ingress container and proxies API routes to the FastAPI sidecar; static frontend files are served by the frontend container. This avoids a separate Static Web Apps deployment and CORS between the dashboard and API. Browser requests authenticate through Entra. FastAPI validates the access token and authorizes each operation using tenant and role from trusted claims/server-side mapping. The browser never supplies an authoritative organization identifier. API reads and writes are scoped by tenant in the shared database. Logs contain correlation IDs, route templates, status, operation duration, dependency class/outcome and numeric token/cost metadata only when actually supplied by the provider; they exclude request bodies, user identifiers, documents, prompts, bearer tokens and secret values.

The application sends only approved synthetic content to Gemini. Retrieval uses an approved synthetic corpus/index; query text must not contain patient details. MCP receives only the minimum structured operation needed and remains private. Concordium access is Testnet and read-only; no audit event body, patient data, opening, signature key or private document is anchored. The audit design anchors non-identifying commitments only. Static assets contain no credentials.

## Trust boundaries and threats

| Boundary / threat | Impact | Required controls and test |
| --- | --- | --- |
| Browser to API: stolen token, XSS, CORS confusion | Account or organization access | Entra auth-code + PKCE, strict API JWT validation, short token lifetime, CSP/security headers, exact CORS, no persistent browser secrets; test expiry, wrong audience/issuer, revoked user and hostile origin. |
| Tenant boundary: manipulated organization/session/claim identifiers | Cross-organization disclosure or mutation | Derive tenant from validated identity, tenant key constraints, transactional repositories and PostgreSQL row-level policy where appropriate; test every read/write endpoint using two tenants and concurrent sessions. |
| LLM/RAG input: direct or indirect prompt injection | Data disclosure or unauthorized tool action | Treat retrieved and uploaded text as untrusted, preserve deterministic backend authorization, allow-list tool operations, never let model output set tenant/role/approval, avoid real data; test direct/indirect injection and tool escalation. |
| API to MCP: malformed response, spoofing, replay, service token leak | Unauthorized insurer operation or false decision | Private ingress, managed identity or rotated service credential, schema and size validation, timeouts, idempotency, explicit approval, safe error mapping; test hostile and unavailable MCP responses. |
| API to Gemini / Concordium: external outage, provider-side retention, prompt disclosure | Service outage, external processing or trust failure | Synthetic-only processing, bounded timeouts/retries, circuit-breaker behavior, provider terms review, no credentials in logs; test timeout and degraded mode. Do not pretend a failed external check is a verified result. |
| GitHub and image supply chain: compromised workflow/dependency/image | Credential theft or code execution | OIDC federation, protected deployment environment, least privilege, pin actions/images, dependency and image scanning, SBOM, provenance, no pull-request deployment credentials; test unauthorized workflow and image rollback. |
| Secrets/storage: overly broad IAM, public database or vault | Secret/data exfiltration | Managed identities, deny public database access, private networking only if cost permits, TLS, encryption, Key Vault RBAC, key rotation, backups and restore tests; verify with Bicep policy tests and access review. |
| Telemetry: prompt or identifier accidentally logged | Sensitive-data disclosure and cost growth | Structured allow-listed fields, content-free exception handling, ingestion limits, sampling and retention; automated tests assert known canary secrets/text never appear in logs. |
| Resource exhaustion: traffic, retries, expensive model loops or log flood | Spend exceeds target / denial of service | API quotas, maximum replicas, request/body/token limits, provider usage caps, log sampling, budget notifications and operational stop runbook; load test under a fixed synthetic volume. Budgets themselves do not stop charges. |
| Concordium operation: accidental Mainnet or auto-signing | Irreversible financial/trust operation | Pin Testnet network/contract and fail closed on mismatch. Verification only; owner signs manually in wallet. Add tests that reject Mainnet configuration and prohibit signing interfaces/keys. |

## Residual risks and release conditions

- PostgreSQL-backed LangGraph checkpoints and shared state are now implemented, but the Compose runtime and two independently running API containers were not exercised because the local Docker daemon was unavailable. Do not scale cloud traffic until those rollout-specific tests are completed.
- The current API uses opaque local credentials rather than Entra-issued tokens; cloud access must remain unavailable until OIDC/JWT validation and backend authorization are implemented and tested.
- The local policy corpus has uncertain rights. A synthetic, independently authored corpus is the only approved initial deployment content in this plan.
- External Gemini processing needs a data-processing and retention review before real documents or personal data are considered.
- Cost budgets are notifications, not hard spending caps. A human on-call action or a separately approved automation/runbook is required to disable services.
- This threat model is a design baseline and is not a penetration test, compliance certification, legal opinion or LGPD determination.
