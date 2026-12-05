# Azure Bicep deployment architecture

## Status and deployment boundary

This is the Phase 04 infrastructure definition for the approved Azure architecture. It is a local implementation only: no Azure resources, budget objects, role assignments, provider registrations, Entra applications, images, or deployments were created. No `what-if` request was sent. The Azure subscription is enabled, but the required resource providers were reported as `NotRegistered`; provider registration remains an owner-approved deployment prerequisite.

The deployment region is pinned to `eastus2`. The subscription and resource-group budget module completes before Bicep begins the billable network, registry, vault, monitoring, database, or compute modules. Budget notifications are alerts, not billing caps. The parameter files default to `deployWorkloads=false` and `enableTraffic=false`. The local `preflight.ps1` rejects public traffic unless workloads, Entra identifiers, an operator-supplied successful migration execution ID, and image references are provided. Bicep itself cannot independently prove that check or the migration execution succeeded; direct deployments that bypass the preflight are outside this guardrail.

## Module layout

| File | Responsibility |
| --- | --- |
| `infra/bicep/main.bicep` | Subscription deployment, resource group, structural parameter constraints, module wiring and non-secret outputs |
| `infra/bicep/modules/network.bicep` | VNet, delegated Container Apps and PostgreSQL subnets, private endpoint subnet, private DNS zones and VNet links |
| `infra/bicep/modules/identity-security.bicep` | Basic ACR with admin user disabled, RBAC Key Vault, vault private endpoint, and separate user-assigned identities for runtime, migration, MCP and image pull |
| `infra/bicep/modules/postgres.bicep` | PostgreSQL Flexible Server 16, private networking, TLS, seven-day backup, 32 GiB storage and `pgcrypto` allowlist |
| `infra/bicep/modules/observability.bicep` | Log Analytics, workspace-based Application Insights and email Action Group |
| `infra/bicep/modules/monitoring-alerts.bicep` | PostgreSQL availability and storage metric alerts |
| `infra/bicep/modules/container-app-alerts.bicep` | Dashboard/API HTTP 5xx and MCP restart metric alerts |
| `infra/bicep/modules/container-apps.bicep` | One public-capable multi-container dashboard/API app, private MCP app, and manual database migration job |
| `infra/bicep/modules/budgets.bicep` | Monthly subscription and resource-group cost alerts |
| `infra/bicep/parameters/*.bicepparam` | Environment names and safe defaults; secret inputs are read from the caller's environment |

Resource names contain the project and environment. A unique suffix is used for globally scoped service names. Images are pinned by OCI SHA-256 digest; the short release identifier is only used for the Container Apps revision suffix. The templates do not build or publish images.

## Data flow and trust boundaries

1. A browser connects over HTTPS to the dashboard's Container App ingress. Nginx proxies API requests to the FastAPI sidecar over localhost inside the same Container App revision.
2. FastAPI validates Entra access tokens and applies its existing RBAC and tenant checks. The frontend's Entra values are build-time Vite variables; each dashboard image must be built with the approved tenant, client ID, and delegated scope. The Bicep code does not create an Entra application.
3. FastAPI uses its dedicated user-assigned identity for only the Key Vault secrets it needs: PostgreSQL application URL, RLS context key, Gemini API key, and MCP token. PostgreSQL remains in a delegated private subnet, with `require_secure_transport=on`. The application URL secret must contain `sslmode=verify-full` and a valid `sslrootcert` path present in the image.
4. The migration job has a separate identity and a manual trigger. It can read the administrator, migrator, application-role, and RLS bootstrap secret values required by `app.tools.prepare_database_roles` and `app.tools.init_database`. Its retry limit is zero so a failure remains visible. Runtime credentials are not available to the MCP container.
5. MCP has a separate identity and internal-only ingress; the dashboard/API app can reach it within the Container Apps environment. Its endpoint is not exposed publicly.
6. Container Apps, PostgreSQL and platform metrics feed Azure Monitor. Log Analytics is configured with a 0.1 GB/day quota and 30-day retention. Application logs must remain content-free; prompts, documents, claim identifiers, bearer tokens and audit payloads are prohibited from telemetry.
7. Gemini and Concordium remain outbound external dependencies. Gemini receives only synthetic and approved content. Concordium remains Testnet-only and read-only from the application; no wallet signing path is introduced here. x402 stays a local simulation.

## Identity and secret boundaries

The image-pull identity receives `AcrPull`. Runtime, migration and MCP identities are distinct. Key Vault data-plane access is limited to named secrets with `Key Vault Secrets User`; the migration job does not receive the runtime Gemini or MCP secret. Administrative credentials are never Bicep outputs. PostgreSQL's application user must remain non-owner and `NOBYPASSRLS`; the migration bootstrap job provisions the role split expected by `docs/POSTGRESQL_OPERATIONS.md`.

Key Vault public network access is disabled and access uses a private endpoint. This means initial secret seeding and later operator rotation require a controlled client with VNet access. A local machine without VPN/private connectivity cannot reach the vault; do not temporarily open the vault to all public networks. Define the approved private operator/bootstrap route before deploying workloads.

Secure PostgreSQL administrator input is marked `@secure()` and read only from `TRUSTREFUND_POSTGRES_ADMIN_PASSWORD` in the local deployment process. `.bicepparam` files contain no credential values. Do not pass secrets as command-line literals, commit local parameter values, or publish deployment logs containing unredacted inputs. Runtime Key Vault references use versionless URLs so Container Apps can follow secret rotation; verify the resulting application revision after a secret change.

## Migration and traffic release sequence

1. Check the active subscription/offer, region/SKU capacity, provider registration prerequisites, exact cost, alert recipient, and the owner's approved secret bootstrap path. Review a subscription-scope `what-if` before any later approved deployment.
2. Deploy the base with `deployMigrationJob=false`, `deployWorkloads=false`, and `enableTraffic=false`, using a secure PostgreSQL bootstrap password and configured owner alert email. This creates billable network, database, registry, vault, monitoring and budget resources; the default is not a free preview.
3. From the approved private operator path, create the required Key Vault secrets. Do not put them into Bicep, source control, or a deployment log. Push the reviewed agent image to ACR and record its digest.
4. Set `deployMigrationJob=true` while keeping `deployWorkloads=false` and `enableTraffic=false`. This creates the Container Apps environment and manual job, but does not create a dashboard/API or MCP app revision. Start the job manually, then inspect its logs and database schema revision `20261204_0003`, RLS, `pgcrypto`, grants, and readiness.
5. Set `deployWorkloads=true` only after the job has completed. Keep `deployMigrationJob=true` so later Bicep deployments retain the job resource. The local preflight makes a read-only `az containerapp job execution show` call and blocks this stage unless the named execution returns `Succeeded`. It validates application image digests and Entra configuration too.
6. Deploy applications with `enableTraffic=false` first. Validate the dashboard/API, internal MCP, database, synthetic RAG strategy and telemetry. The app ingress remains internal.
7. Only after all checks pass, use a separate preflight and reviewed deployment with `enableTraffic=true`. The API still requires working Entra authentication and deterministic backend authorization. No traffic is enabled by default.
8. Run synthetic smoke and restore tests, inspect costs/alerts and verify no prohibited content entered telemetry before accepting the environment.

The template does not define CI/CD, Entra application registration, Static Web Apps, Blob Storage, automatic schema migration at app startup, or automated deletion. Those remain separate phases/owner decisions. The migration-to-workload gate is an operator-run local preflight plus explicit Bicep flags; a principal with direct deployment rights can bypass it. Enforce deployment permissions operationally and do not promote a revision outside this sequence. A failed deployment or migration is not automatically rolled back; preserve the prior image and database backup and follow the documented recovery procedure.

## Cost controls and limits

The database is the persistent baseline and cannot scale to zero. Container Apps replicas scale from zero and are bounded; the database uses B1ms, 32 GiB, no HA, and seven days of local-region backups. A 0.1 GB/day Log Analytics cap and 30-day retention reduce routine ingestion. The budget thresholds notify at 50%, 80%, and 100% actual spend, and 80%/100% forecast spend, at both subscription and resource-group scope. Alerts do not stop consumption.

Verified public list-price components for East US 2 (USD, tax/credits/offer discounts excluded): B1ms PostgreSQL compute is $0.017/hour ($12.41 per 730 hours); 32 GiB Premium SSD storage is $0.115/GiB-month ($3.68/month). The known PostgreSQL floor is therefore **$16.09/month** before Key Vault, ACR, Private Link, private DNS, Container Apps usage above monthly grants, monitoring overages, egress and taxes. Backup storage up to 100% of provisioned storage is included; additional backup is listed at $0.095/GiB-month. Pricing must be rechecked before provision because rates and offers can change.

Container Apps Consumption has a subscription-level monthly grant of 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million HTTP requests. At the configured one-replica baseline (dashboard/API combined: 1.0 vCPU/2.0 GiB, MCP: 0.25 vCPU/0.5 GiB), continuous 730-hour operation would consume about 3.285 million vCPU-seconds and 6.57 million GiB-seconds, before any extra replica or migration-job use. That is substantially above the grants. The implementation therefore does not claim scale-to-zero keeps a continuously used service under $50.

The exact total has not been proven below the $45 resource-group gate: the subscription's credit eligibility is unconfirmed and the current public price responses for ACR, private endpoints/private DNS and Application Insights did not return usable regional amounts. Private endpoints incur additional charges. Re-run the Azure Pricing Calculator against the exact subscription offer and eastus2 SKUs, including runtime hours, log ingestion and networking; do not deploy unless the verified total is no more than $45/month and the post-credit continuity plan is approved. Budget alerts are not a hard spending cap.

The following are not included in the Azure estimate: Gemini provider charges/quotas, tax, data transfer beyond included allowances, future GitHub Actions usage, and possible service support costs. Do not assume the $200 trial credit, PostgreSQL free offer, or free-tier eligibility applies without confirming the subscription offer.

## Operational limits and blockers

- `Microsoft.App`, `Microsoft.DBforPostgreSQL`, `Microsoft.ContainerRegistry`, `Microsoft.KeyVault` and `Microsoft.Insights` were observed as `NotRegistered`. This work did not register any provider.
- The image build/release pipeline is intentionally absent. Before a later deployment, the dashboard image must be built with Entra Vite arguments and all images must be reviewed, pushed, scanned and pinned by digest.
- The root API image currently does not package the local RAG corpus/index. Local indexes are derived, private artifacts, and the upstream policy corpus has unresolved redistribution rights. The cloud image cannot claim RAG readiness until an independently authored, authorized synthetic corpus and reproducible index build/serving strategy are approved. No corpus or local index was copied or uploaded by this phase.
- Manual Key Vault seeding requires private connectivity. Establish a private operator route first.
- PostgreSQL B1ms provides one vCore and 2 GiB RAM, no HA, and is not validated for production load. The Compose/Docker environment was unavailable in this session, so no image build, runtime check, private RLS deployment test, or cloud test was performed.
- The required price ceiling remains unverified; the known fixed database floor leaves limited room for network and container charges.
- The local preflight verifies the named migration execution state using Azure CLI and blocks the supported application-release path unless it is `Succeeded`. A subscription owner can bypass this local check by deploying Bicep directly; no CI/CD or Azure Policy is configured in this phase.

## Local validation commands

These commands are local-only. Do not run deployment commands as part of Phase 04. Run the preflight before a later, separately approved deployment:

```powershell
az bicep build --file infra/bicep/main.bicep --outfile $env:TEMP\trustrefund-main.json
az bicep build --file infra/bicep/modules/monitoring-alerts.bicep --outfile $env:TEMP\trustrefund-alerts.json
az bicep lint --file infra/bicep/main.bicep
./infra/bicep/preflight.ps1 -Environment dev -ParameterFile dev.bicepparam
```

The preflight reads but never prints passwords, digests, email, or identity inputs. For the base/migration stages it makes no Azure request; when `deployWorkloads=true`, it queries only the named job execution status and performs no deployment. Bicep's compile-time type checks enforce secure password length and image digest string length, but cross-parameter release gates are implemented only in this local script; reviewers must not bypass it. The `enableTraffic` switch remains false until the operator has checked the real migration execution and Entra configuration.

## Official references

- [Azure Container Apps billing and monthly grants](https://learn.microsoft.com/azure/container-apps/billing)
- [PostgreSQL Flexible Server pricing](https://azure.microsoft.com/pricing/details/postgresql/flexible-server/) and [private VNet networking](https://learn.microsoft.com/azure/postgresql/network/concepts-networking-private)
- [Container Apps Key Vault references](https://learn.microsoft.com/azure/container-apps/manage-secrets) and [managed identity security](https://learn.microsoft.com/azure/container-apps/security)
- [Key Vault RBAC](https://learn.microsoft.com/azure/key-vault/general/rbac-guide)
- [Container Apps metrics and request dimensions](https://learn.microsoft.com/azure/container-apps/metrics)
- [PostgreSQL availability and storage metrics](https://learn.microsoft.com/azure/postgresql/monitor/concepts-monitoring)
- [Azure Monitor pricing](https://azure.microsoft.com/pricing/details/monitor/) and [Log Analytics daily caps](https://learn.microsoft.com/azure/azure-monitor/logs/daily-cap)
- [Azure budget behavior](https://learn.microsoft.com/azure/cost-management-billing/costs/tutorial-acm-create-budgets)
- [Secure Bicep parameters](https://learn.microsoft.com/azure/azure-resource-manager/bicep/parameters)
