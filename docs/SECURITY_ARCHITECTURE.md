# Security architecture

## Authentication and authorization

The API accepts short-lived opaque bearer credentials issued individually by a trusted provisioning operator. Each credential is bound to one pseudonymous subject, one organization, one role and a requested subset of that role's scopes. The server stores only SHA-256 fingerprints of CSPRNG-generated 256-bit secrets and validates expiration and revocation for each request. Rotation atomically revokes the old credential and creates its replacement. The application exposes no credential issuer endpoint. An OAuth2/OIDC identity provider can replace local issuance when enterprise SSO, MFA and user lifecycle management are available. If JWTs are introduced, validate issuer, audience, expiration, token type and explicitly allowed algorithms, and retain a revocation strategy. [JWT Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725.html)

| Role | Maximum permissions |
| --- | --- |
| Administrator | Reset in-memory sessions for the administrator's organization |
| Operator | Chat, assigned insurer records, audit event creation, protocol request and explicit execution after approval |
| Analyst | Chat, assigned insurer records, audit reads and approval of another subject's protocol request |
| Auditor | Audit reads and proof verification |
| Reconciler | List submitted events, fetch unsigned handoffs, attach receipts and verify status |
| Consumer | Request and redeem a synthetic verification quote |
| Commerce approver | Approve another subject's synthetic quote within the same organization |

Missing or invalid credentials return 401. Missing scopes return 403. A foreign audit UUID resolves as 404 in the caller's database. `/health` exposes only a static uptime response. The audit proof and receipt responses expose commitment and status fields. Full openings require the audit-read scope. Administrative credential provisioning is restricted to the trusted host operator.

## Tenant isolation and resource controls

The backend derives tenant and subject from the authenticated credential. A chat checkpoint uses the ordered organization, subject and session ID tuple, so matching client session IDs cross neither subject nor organization boundaries. Attachments, decisions and history held in a checkpoint inherit that boundary. Audit storage selects a database file by validated tenant identifier. The currently bundled policy corpus is a deployment-wide synthetic policy reference; per-tenant policy uploads and indexes are outside this deployment.

Insurer access requires both the operation scope and an explicit subject-to-card assignment. The backend denies conflicting assignments across organizations and permits only the three known insurer operations. The Compose simulator is private to its service network and requires a service-only bearer secret. Those controls presume trusted host configuration and network segmentation. Direct service-credential holders can bypass application policy. Keep that credential out of user clients.

The API limits authenticated traffic to 60 requests per identity per minute and 100 chat turns per identity per UTC day, with 1,000 chat turns per organization per day. These are request quotas, not provider token budgets. A bounded ASGI reader caps POST/PUT/PATCH bodies at 6 MiB, including streamed bodies. Chat text is capped at 8,000 characters. Base64-encoded uploads are capped at 4 MiB decoded, require supported file signatures, and have PDF page, image pixel and OCR timeout limits. Configure the edge proxy with pre-authentication throttling, connection limits, read deadlines and TLS for non-loopback access. CORS defaults to no allowed origins. Configure exact HTTPS or loopback origins and use Authorization headers. Validation responses omit submitted values. Structured security events log action and outcome without credentials, identifiers, documents or prompts. [OWASP API Security](https://devguide.owasp.org/en/07-training-education/07-api-top-ten/)

## Agent and approval boundaries

Social engineering and document instructions can still affect model classifications. Triage and extraction separate system instructions from untrusted input, use structured outputs and reject triage card IDs missing from the user text. The model has no authority to select MCP endpoints, expand a caller's scope, approve protocols or authorize payment. Treat retrieved text and all model outputs as untrusted. Existing citation and reimbursement checks constrain model proposals. Inspect model telemetry configuration and keep debug prompt tracing disabled. The current provider flow is approved for synthetic material only. Pattern matching cannot guarantee detection or redaction of real personal data. [OWASP Prompt Injection](https://genai.owasp.org/llm2026/llm012026-prompt-injection/)

The graph can produce a pending protocol request for an authorized operator. The server binds it to the organization, requester, exact payload fingerprint and a 15-minute expiry. A different analyst in the same organization must review the underlying facts through an authorized workflow and match their fingerprint against `GET /security/approvals`. That endpoint returns the approval ID, fingerprint and expiry. The analyst approves with `PUT /security/approvals/{id}` using the agreed `payload_digest`. To reproduce the fingerprint, hash UTF-8 JSON for the complete `carteirinha` and `payload` object with sorted keys, ASCII escapes and compact separators. The original operator explicitly submits that object to `POST /security/protocols/{id}/execute`. The backend checks the active Concordium identity, consumes the matching approval once and only then calls the simulator. If the call fails after consumption, reconcile the external outcome before reapproval. Production needs a protected review UI, an external idempotency key and a reconciliation process. Wallet approval remains external and manual. The agent has no financial execution or blockchain signing capability.

## Local operation and migration

1. Set `TRUSTREFUND_SECURITY_DB`, `TRUSTREFUND_AUDIT_DIRECTORY`, the existing identity pins and an explicit synthetic `TRUSTREFUND_INSURER_ASSIGNMENTS` map. Configure a private random `MCP_OPERADORA_TOKEN` for the simulator and API. Restrict filesystem permissions or Windows ACLs for databases, WAL files, outputs and backups. Use a secret manager for shared environments.
2. Create the ignored `security-local/` directory. Provision each role from a trusted shell, for example `python -m app.tools.credentials --database security-local/access.sqlite3 issue --tenant demo --subject operator --role operator --scope chat:run --ttl 3600 --output security-local/operator.secret`. Deliver the one-time output through an approved private channel. Keep only a credential identifier in administrative records.
3. Use `issue --replace <credential-id>` with the same organization and subject to rotate a credential, or `revoke <credential-id>` to revoke it. Verify emergency revocation against a new request. Requests already in flight may finish. Rotate provisioned secrets after suspected disclosure.
4. To adopt a Phase 06 audit database, stop writers, take a SQLite backup and explicitly assign it to the verified owning organization by restoring it into `TRUSTREFUND_AUDIT_DIRECTORY/<tenant>.sqlite3`. Preserve the source database and verify an existing proof. Do not guess the organization or copy related WAL files independently. The application does not auto-import the former shared store.

SQLite is suitable for local, single-host use. Conversation checkpoints are process-local. Distributed deployment needs a shared PostgreSQL checkpoint and audit store, tenant-keyed constraints and row-level policies, and atomic Redis-based limits. Test scoped resets and tenant isolation under multiple workers before enabling horizontal routing. Deploy enterprise SSO, MFA, centralized security logs and scoped service identities at that stage.

## Privacy and assurance

Before processing real data, establish applicable legal bases and controller/processor roles, retention and deletion policies, a data-subject rights workflow, vendor and international transfer assessment, least-privilege operational review, incident response and a documented impact assessment where applicable. Validate these with qualified privacy and legal specialists. The synthetic implementation has no certification. [ANPD security guidance](https://www.gov.br/anpd/pt-br/assuntos/seguranca-e-boas-praticas)

## Dependency and source review

Run `python -m pip_audit` in the installed Python environment, `python -m bandit -r app mcp evaluation ingest`, and `npm audit` in `audit-chain/`. The Phase 07 observed scan found 59 Python advisory entries across MCP, Pillow and pip and three moderate npm entries related to a transitive UUID dependency. Upgrading MCP to 1.30.0, Pillow to 13.0.0, pip to 26.3 and overriding the SDK's UUID dependency to 11.1.1 cleared the reported advisories in the rescanned local environments. The remaining Bandit low-severity B404 concerns the subprocess exception dependency used by the Testnet verifier. The verifier uses a fixed executable and script, passes the validated transaction hash as an argument, imposes a timeout and runs without a shell. Scanner results are a point-in-time check of the audited environments.
