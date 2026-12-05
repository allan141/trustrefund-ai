# Azure deployment readiness checklist

This checklist is a release gate for the first Azure deployment. A source change or a successful Bicep compile is not evidence that a cloud integration works. Do not mark an item complete without a reproducible test result and an attached, non-sensitive evidence reference.

| Gate | Required evidence | Status after Phase 04 |
| --- | --- | --- |
| Rebuild and scan agent, dashboard and MCP images | Docker build logs, image scan output and registry digests | **Blocked** — Docker daemon/runtime integration was not available for this phase; no images were built or pushed |
| Validate integrated Docker Compose stack | All required health checks and a successful end-to-end synthetic run | **Pending** — Compose syntax is checked separately; services were not started here |
| Migrate a representative database from the previous schema | Restored synthetic database, Alembic upgrade result and schema audit | **Pending** — no Azure/local database was changed in this phase |
| Import a representative synthetic SQLite database | Row counts, integrity checks and tenant boundary verification | **Pending** — no database import was run |
| Back up and restore PostgreSQL after revision `20261204_0003` | Backup checksum, restore log and application readiness check | **Pending** |
| Run two independent FastAPI instances | Shared PostgreSQL sessions/checkpoints and isolation evidence | **Pending** |
| Run a complete synthetic reimbursement through dashboard, API and MCP | Trace/correlation ID, grounded evidence, deterministic outcome, approval and audit record | **Pending** |
| Validate forced RLS and `pgcrypto` on Azure Flexible Server | Cross-tenant read/write denial, role attributes, extension availability and HMAC context tests | **Blocked** — no Azure resources were provisioned |
| Validate Microsoft Entra ID | Real OIDC issuer/audience/JWKS/token path with RBAC and tenant checks | **Blocked** — no application registrations were created |
| Validate Key Vault and Managed Identity | Private endpoint DNS/connectivity, secret reference rotation, least privilege and runtime readiness | **Blocked** — no Azure resources or secrets were created |
| Validate Application Insights export | Real sampled trace/metric delivery and inspection for sensitive values | **Blocked** — no Azure resources or telemetry were exported |
| Triage the 13 broad Ruff exception catches from Phase 03.1 | Each occurrence reviewed with a functional/security disposition; no broad suppressions | **Pending** — no Ruff exception changes were made in Phase 04 |
| Resolve code/document licensing and corpus authorization | Provenance inventory and written redistribution/processing authorization or independent replacement | **Pending** — no code or corpus rights changed in this phase |
| Confirm subscription offer, credits and benefits | Azure billing/Cost Management evidence and SKU offer eligibility | **Pending** — not inferred from the account's promotional credit |
| Verify complete monthly cost is at or below $45 | Azure Pricing Calculator export for East US 2, networking, log volume, image registry, runtime, database and egress | **Blocked** — known PostgreSQL floor is $16.09/month; required ACR/Private Link/App Insights account-specific totals were unavailable |
| Confirm required provider registration and quotas | Read-only provider/region quota output; separately approved registration plan | **Blocked** — the providers were observed `NotRegistered`; none were registered |
| Establish a private operator route to Key Vault | Tested VNet-connected operator path for initial secret seeding and rotation | **Pending** — the local workstation has no validated private route |
| Approve a corpus/index deployment strategy | Rights-cleared synthetic corpus and reproducible index-generation/serving procedure | **Blocked** — no corpus or derived local index was uploaded or packaged |
| Review a remote Bicep `what-if` | Subscription-scope diff showing only intended changes, with all prerequisites already present | **Pending** — no resource group exists for this deployment and no remote request was sent |

## Phase 04 evidence

The Bicep templates compile and lint locally, and both parameter files build with synthetic process-level inputs. Those are static validations only. Azure CLI read-only checks previously observed an enabled subscription, East US 2 availability, and the listed providers as `NotRegistered`. No provider registration, resource, deployment, `what-if`, Entra application, or Key Vault secret was created.

The private cloud architecture is not approved for production until every blocked/pending gate above has evidence and the cost ceiling is verified. This document must be updated in a later phase after actual tests; do not carry Phase 04's static compile result forward as cloud validation.
