using '../main.bicep'

param environment = 'prod'
param resourceGroupName = 'rg-trustrefund-prod-eus2-001'
param location = 'eastus2'
param ownerAlertEmail = readEnvironmentVariable('TRUSTREFUND_AZURE_ALERT_EMAIL', '')
param postgresqlAdminPassword = readEnvironmentVariable('TRUSTREFUND_POSTGRES_ADMIN_PASSWORD', '')
param deployWorkloads = false
param deployMigrationJob = false
param enableTraffic = false
param imageTag = readEnvironmentVariable('TRUSTREFUND_IMAGE_TAG', 'phase04-placeholder')
param imageDigests = {
  agent: readEnvironmentVariable('TRUSTREFUND_AGENT_IMAGE_DIGEST', 'sha256:0000000000000000000000000000000000000000000000000000000000000000')
  dashboard: readEnvironmentVariable('TRUSTREFUND_DASHBOARD_IMAGE_DIGEST', 'sha256:0000000000000000000000000000000000000000000000000000000000000000')
  mcp: readEnvironmentVariable('TRUSTREFUND_MCP_IMAGE_DIGEST', 'sha256:0000000000000000000000000000000000000000000000000000000000000000')
}
param entraClientId = readEnvironmentVariable('TRUSTREFUND_ENTRA_CLIENT_ID', '00000000-0000-0000-0000-000000000000')
param entraAudience = readEnvironmentVariable('TRUSTREFUND_ENTRA_AUDIENCE', 'api://00000000-0000-0000-0000-000000000000')
param entraAllowedTenants = readEnvironmentVariable('TRUSTREFUND_ENTRA_ALLOWED_TENANTS', '00000000-0000-0000-0000-000000000000')
param entraRequiredScope = readEnvironmentVariable('TRUSTREFUND_ENTRA_REQUIRED_SCOPE', 'access_as_user')
