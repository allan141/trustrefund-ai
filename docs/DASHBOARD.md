# Enterprise workspace dashboard

## Run locally

Configure the API with the authorized synthetic corpus and index, the existing Testnet identity pins, and the security database. Provision individual credentials with `app.tools.credentials`. The operator demonstration uses `chat:run`, `claims:read`, `insurer:read` and any separately authorized audit or protocol scopes. An analyst can use `protocol:approve` and `audit:read`. An auditor with `audit:verify` can recheck a finalized event. A consumer and a distinct commerce approver exercise the optional simulated exchange.

Install frontend dependencies with `npm ci` in `frontend/`. Run `npm run dev` there with the API listening on loopback port 8000. Open `http://127.0.0.1:5173/`. Alternatively, configure the same synthetic backend in Compose and use `docker compose up --build`. The dashboard listens on loopback port 8080 and proxies `/api/` to FastAPI. Both deployments present one origin to the browser. Serve behind TLS and an approved reverse proxy outside loopback.

## Architecture and stack

React 19 and Vite 8 produce a static SPA. TypeScript 6 runs in strict mode. Lucide supplies the icons and a project-specific CSS token system handles light and dark presentation and responsive navigation. Native controls, typed HTTP calls and compact CSS charts meet the current requirements with one client runtime. A React server framework, component framework, query cache and charting or form libraries can be considered once the application needs their additional capabilities. Chromium tests use Playwright with a locally installed Chrome channel.

`main.tsx` manages the workspace session and navigation. `api.ts` owns same-origin transport. `workspace.tsx` contains operations and governance views. `tools.tsx` contains the assistant and commerce interactions. `ui.tsx` contains shared feedback and async loading components. The browser holds credentials and chat transcripts in memory and clears them on sign-out or a rejected credential. A reload requires reauthentication. The API is the authority for scope and organization enforcement.

| Surface | Data and actions |
| --- | --- |
| Overview | Counts and decision breakdown from the latest accessible claim, approval and audit responses. Missing scopes and empty data are explicit. |
| AI Assistant | Real `POST /chat`, supported attachment upload, in-memory session history, policy citations, failure and retry states, and optional audit creation. |
| Claims | The current subject's latest snapshot per session, filter and evidence details. The backend retains decision, category and allowed citation IDs. |
| Approvals | Pending queue, fingerprint confirmation, approval and rejection for a distinct authorized analyst. Protocol execution still requires the original operator and exact reviewed payload through the existing backend workflow. |
| Audit Trail | Tenant-scoped summary, commitment, confirmation state, official transaction links and scope-gated verification. Summaries omit private openings. |
| Agent Identity | Documented token 1532, finalized registration, verified badge and official Agent Card links. |
| Agent Commerce | Live local simulation API with separate consumer and approver credentials. No wallet integration or live settlement. |
| Users & Access | The backend-reported organization, current subject and granted scopes. Credential lifecycle stays in the trusted CLI. |
| Settings | Session-local theme and English/Portuguese navigation, plus a confirmed organization checkpoint reset for the administrator. English remains the initial language. Full translation is future work. |

### Added backend contracts

- `GET /workspace/v1/me` returns the current validated subject, tenant and scopes.
- `GET /workspace/v1/claims` requires `claims:read` and lists up to 100 latest snapshots restricted by tenant and subject. Chat persistence for this scope does not retain the conversation or attachments in the snapshot table.
- `GET /audit/v1/events` requires `audit:read` and lists up to 100 summaries for the current tenant.
- `PUT /security/approvals/{id}/reject` requires `protocol:approve` and the exact payload digest. The requester and other organizations are denied.

## Verification

Run `npm run lint`, `npm run typecheck`, `npm run build`, `npm audit` and `npm test` in `frontend/`. Playwright starts separate local services and uses a synthetic graph fixture for reproducible decisions. Authentication, tenant-scoped storage, independent approval and simulated commerce run against actual backend routes. The desktop and mobile screenshots are generated in the ignored `frontend-local/` directory. The existing Testnet audit proof can be exercised separately using the live verifier and the explicitly imported demo tenant database.

## Limitations and Phase 10

The claim register is a read model of decisions observed through chat. It has no insurer search, editing or historical export. Conversation history is scoped to the authenticated tenant, subject and session; PostgreSQL mode shares checkpoints, claim snapshots, audit rows and quotas across API processes. The interface displays at most the API's most recent 100 claim snapshots and audit summaries. Enterprise identity provisioning remains a host operation. Complete independent API process and Compose runtime checks before multi-instance rollout.

Phase 10 should measure model and retrieval latency separately from browser and Testnet latency, trace authenticated requests without collecting content or credentials, track availability and queue age, and load-test isolation through the proxy with multiple workers.
