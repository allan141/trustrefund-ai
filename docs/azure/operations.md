# Azure demonstration operations

## Deployment boundary

The Azure Bicep templates and local workflows prepare a future deployment; no Azure resource has been provisioned or validated. The expected topology keeps dashboard and API behind one Container Apps ingress, PostgreSQL Flexible Server private, MCP internal, and secrets behind Key Vault with separate managed identities. RAG corpus/index artifacts are not packaged into the application image. Keep public ingress disabled until Entra, RAG authorization, migration, security, and cost gates pass.

## Pre-provision checklist

1. Confirm the active subscription offer, region/SKU availability, provider registration permissions, remaining credits and expiry in the Azure portal/CLI.
2. Build a fresh price estimate for all resources: PostgreSQL compute, storage and backup, VNet/subnets/private DNS/private endpoints, ACR, Key Vault, Container Apps, Log Analytics/Application Insights ingestion, egress and taxes. The current documented PostgreSQL floor is approximately USD 16.09/month; this is not a total. Budget alerts at USD 45 and USD 50 are notifications, not spend caps.
3. Require a consolidated total at or below USD 45/month and an explicit owner approval before any billable deployment. Plan how to continue or remove the system before the 30-day promotional credit expires.
4. Verify the upstream code license/permission, PyMuPDF licensing route, synthetic corpus processing approval, exact hosted image digests, Entra issuer/audience/scope configuration, OIDC trust subject, private operator connectivity for Key Vault, and a successful PostgreSQL migration/restore drill.
5. Review a subscription-scope `what-if`. This is a preview of proposed changes, not a price guarantee and not a substitute for checking the account offer.

## GitHub OIDC

`.github/workflows/azure-preflight.yml` is manually dispatched and read-only. It uses `id-token: write` only in that job, then authenticates with `azure/login` using repository variables `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, and `AZURE_SUBSCRIPTION_ID`. Set `AZURE_OIDC_PREFLIGHT_ENABLED=true` only after an Entra federated credential is deliberately created for this exact repository/environment and its permissions are reviewed. Store alert email and the Bicep bootstrap password as environment secrets, never as repository files. Do not create an Entra app or federated credential without the owner's approval.

Protect the `azure-readonly` environment with branch restrictions, required reviewer(s), and no self-review if the GitHub plan supports it. The workflow has **no deploy command**. A future deployment workflow must be added only after separate financial and operational approval; require manual dispatch, a protected GitHub environment reviewer, verified database migration, pinned image digests, `enableTraffic=false` for initial validation, and a second explicit approval before public traffic. Do not grant broad subscription Contributor merely to run preflight; assess the scope needed by Azure's `what-if` operation with the owner.

No workflow is allowed to deploy on `push` or `pull_request`. Azure deployment is not proven by compiling Bicep or running `what-if`.

References: [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage), [Microsoft guidance for GitHub Actions and Bicep](https://learn.microsoft.com/azure/azure-resource-manager/bicep/deploy-github-actions), [Bicep CLI commands](https://learn.microsoft.com/azure/azure-resource-manager/bicep/bicep-cli).

## Monitoring and incident response

- Keep App Insights export opt-in and sample traces. Do not include prompts, attachments, credentials, bearer tokens, claim identifiers, audit openings, or model content in telemetry.
- Alert on database availability/storage, container 5xx/restarts, budget forecast/actual thresholds, and unusual ingestion. Alerts do not stop workloads or charges.
- On an incident, disable public ingress/revision traffic through an owner-reviewed change, preserve encrypted database backups and sanitized logs, rotate affected Key Vault values, and review access/audit records. Avoid exporting raw audit events.
- Keep an image digest and compatible database backup for a rollback. Apply backward-compatible schema first. Do not assume a Bicep deployment will roll back PostgreSQL or application data.

## Safe removal plan

Removal requires explicit approval because it destroys resources/data and may terminate backups. First stop public traffic; export and verify any data that must be retained; record token/transaction identifiers and required audit evidence; confirm retention/legal obligations; then review the exact resource-group and subscription impact with `what-if`. Delete only the dedicated TrustRefund resource group after verifying its name, contents, backups, and dependencies. Check Cost Management after deletion for retained backup, Log Analytics, networking, registry storage, and egress charges. Budget alerts are not hard limits. Never delete a resource based only on a generated name, and do not remove unrelated subscription resources.
