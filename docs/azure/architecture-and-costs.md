# Azure deployment architecture and cost guardrails

## Status and scope

Phase 01 is a read-only planning phase. No Azure resource, budget, action group, provider registration, or billing-plan change has been created. This document records a proposed deployment for explicit owner review.

The deployment region is `eastus2` (East US 2). Azure CLI 2.87.0 returned an enabled default subscription and listed East US 2 as an available location. The subscription identifier and account email are intentionally omitted from this public document. The subscription quota query returned no usable values. Required resource providers were reported as `NotRegistered`; provider registration is a mutation and must be separately reviewed during a future deployment phase. Free-tier eligibility and the current credit balance could not be established by CLI in this session. Confirm both in Azure Cost Management before provisioning.

## Proposed components

| Component | Proposed use | Cost and availability control |
| --- | --- | --- |
| Azure Container Apps | One public app serves the React/TypeScript dashboard through its Nginx front container and FastAPI through an API sidecar in the same Container App revision; the MCP simulator is a separate private app | Consumption workload profile, minimum replicas 0, bounded maximum replicas, explicit CPU/memory and HTTP scaling. Scale-to-zero reduces compute charges but introduces cold starts. Keep MCP ingress internal. |
| Azure Static Web Apps | Deferred | Not part of the initial deployment. Reconsider only after measuring the single-app design and approving the additional service/plan implications. |
| Azure Database for PostgreSQL Flexible Server | Shared, durable sessions/checkpoints, access state, quotas, approvals, audit and payment simulation records | Start with the smallest supported Burstable SKU and free allowance only after account eligibility is confirmed. This is a stateful fixed cost while running; it does not scale to zero. Use private networking only after modeling its added cost and complexity. |
| Azure Container Registry | Store deployment images | Same region as Container Apps, smallest suitable tier, retention policy and image cleanup. Recheck free offer and SKU price. GitHub Container Registry remains a cost fallback, but ACR is retained in the approved design. |
| Azure Key Vault | Gemini and MCP secrets, with managed identity access | Container Apps system-assigned identity and least-privilege secret read. No secret values in Bicep parameters, images or GitHub logs. |
| Microsoft Entra ID | Human authentication and enterprise identity | OIDC authorization-code flow with PKCE for the SPA; API validates issuer, audience, signature, expiry and tenant. Backend authorization remains mandatory. |
| Application Insights and Azure Monitor | Request/dependency telemetry, alerts and cost visibility | Content-free structured events, sampling, bounded retention and ingestion alerts. No prompt, document, bearer token, claim identifier or audit opening in telemetry. |
| Bicep | Reproducible infrastructure | Modular, parameterized by environment and region. Review `what-if` output and cost estimate before deployment. |
| GitHub Actions | Validate, scan, build and deploy | GitHub OIDC federation; short-lived identity scoped to the deployment resource group. Separate validation from protected deployment environments. |

Keep Gemini, hybrid RAG, MCP and Concordium Testnet behavior. Gemini continues as an external provider. The MCP simulator is internal to the Container Apps environment. Concordium calls remain Testnet-only, read-only for verification, with wallet signatures performed manually by the owner. x402 remains a clearly labeled local simulation; do not present it as settlement.

The dashboard container proxies API requests using `TRUSTREFUND_API_HOST`. Use `agent` for the local Compose network; within the Azure Container App multi-container revision, configure the dashboard sidecar to use `localhost` for the API sidecar.

## Cost target and operating envelope

The target is **less than US$50/month after promotional credits**, while preserving the listed service choices. It is a planning constraint, not a guaranteed quote. Azure's public pricing pages do not expose a usable account-specific total in this audit, and the subscription's offer eligibility and current credit balance were not available through the CLI commands used. Before provisioning, enter East US 2, exact SKUs, expected hours, storage, backups, request volume, log ingestion and egress in the Azure Pricing Calculator; proceed only if the estimate is at most US$45/month, leaving a reserve under the US$50 target.

Cost assumptions to validate:

- Container Apps Consumption publishes monthly per-subscription free grants of 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million external HTTP requests. An app at zero replicas has no resource-consumption charge. Usage above grants, active replicas, network and other attached services can cost money.
- PostgreSQL is the principal fixed monthly cost. The Azure free-account offer lists 750 hours of Burstable B1ms Flexible Server, 32 GB storage and 32 GB backup for 12 months for eligible subscriptions. Do not assume the offer applies until billing confirms it. After the offer, compute, storage and backup charges continue while the database is in service. Stopping the server does not remove storage charges, and Azure documents automatic restart after seven days.
- The frontend and API share one Container App resource, avoiding a separate Static Web Apps plan and cross-origin API calls in the initial deployment. The container image/revision must expose Nginx as ingress and route API paths to FastAPI over the app's internal container network. Validate multi-container support and memory sizing before deployment.
- ACR, Key Vault operations, Log Analytics/Application Insights ingestion and egress must be priced from the exact selected SKUs and measured usage. Free allowances may be temporary or account-specific.
- Gemini usage is outside Azure billing. Set and monitor its own provider-side usage limits and budget. Concordium Testnet has no Mainnet usage in this design.

Use a subscription monthly budget of US$50 and a resource-group budget of US$45, each with actual-cost notifications at 50%, 75%, 90% and 100%, plus forecast notifications at 80% and 100%, if the account offer supports these alerts. Add an Action Group to notify the owner. Budget notifications do not stop resources or consumption, and cost data/alerts can be delayed. Also limit Container Apps maximum replicas, image retention, database storage, log retention and request quotas. These are guardrails, not a hard billing cap.

After the US$200/30-day trial credit expires, service continuity depends on the subscription offer. Do not change it to Pay-as-you-go without explicit owner approval. Before expiry, either obtain approval to upgrade and verify the projected recurring total remains below US$50, or export/back up approved synthetic state and remove the deployment in a separately approved action. Never assume a budget alert will shut the environment down.

## Resource naming and organization

Use one resource group per environment and region. Suggested names (confirm Azure-specific global uniqueness and length constraints during Bicep validation):

| Resource | Naming pattern |
| --- | --- |
| Resource group | `rg-trustrefund-dev-eus2-001` |
| Container Apps environment | `cae-trustrefund-dev-eus2-001` |
| API app | `ca-trustrefund-api-dev` |
| MCP app | `ca-trustrefund-mcp-dev` |
| PostgreSQL server | `psql-trustrefund-dev-<unique>` |
| Database | `trustrefund` |
| Key Vault | `kv-trustrefund-dev-<unique>` |
| Container Registry | `acrtrustrefunddev<unique>` |
| Log Analytics workspace | `law-trustrefund-dev-eus2` |
| Application Insights | `appi-trustrefund-dev-eus2` |
| Static Web App (deferred) | `swa-trustrefund-dev` |

Apply `project=trustrefund-ai`, `environment=dev`, `owner`, `costCenter`, `dataClass=synthetic`, and `managedBy=bicep` tags where supported. Production must use separate resources, identities and approvals; do not promote the development database or secret store in place.

## Deployment boundaries

Public ingress is limited to the dashboard and API. The API trusts Entra-authenticated subjects and performs its own RBAC and tenant checks. The MCP simulator has no public ingress and accepts only the API's managed identity or a private service credential from Key Vault. PostgreSQL accepts connections only from the approved application path. Key Vault access is identity-based. GitHub deploy identity has only the actions needed for the selected resource group and cannot read application secrets. Operational users do not receive direct database or vault access by default.

Use TLS for all external calls. Do not put patient data, policy corpus documents of uncertain rights, derived indexes, evaluation outputs, approval records, local SQLite files, or Concordium signing material into the cloud deployment. The first deployment uses only approved synthetic demo records and an independently authored, synthetic RAG corpus.

## Official references

- [Container Apps billing](https://learn.microsoft.com/azure/container-apps/billing) and [scaling](https://learn.microsoft.com/azure/container-apps/scale-app)
- [PostgreSQL Flexible Server pricing](https://azure.microsoft.com/pricing/details/postgresql/flexible-server/) and [free account allowance](https://azure.microsoft.com/pricing/purchase-options/azure-account)
- [Container Apps multi-container apps](https://learn.microsoft.com/azure/container-apps/containers) |
- [Container Registry pricing](https://azure.microsoft.com/pricing/details/container-registry/), [Key Vault pricing](https://azure.microsoft.com/pricing/details/key-vault/), and [Azure Monitor pricing](https://azure.microsoft.com/pricing/details/monitor/)
- [Azure budgets](https://learn.microsoft.com/azure/cost-management-billing/costs/tutorial-acm-create-budgets) and [cost alerts](https://learn.microsoft.com/azure/cost-management-billing/costs/cost-mgt-alerts-monitor-usage-spending)
- [Container Apps Key Vault references](https://learn.microsoft.com/azure/container-apps/manage-secrets) and [GitHub Actions OIDC](https://learn.microsoft.com/azure/developer/github/connect-from-azure-openid-connect)
