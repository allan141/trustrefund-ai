targetScope = 'subscription'

@description('Deployment stage. Use dev for the first synthetic environment.')
@allowed([
  'dev'
  'staging'
  'prod'
])
param environment string

@description('Resource group name; use one isolated resource group per environment.')
param resourceGroupName string = 'rg-trustrefund-${environment}-eus2-001'

@description('Azure region. East US 2 is the approved project region.')
@allowed([
  'eastus2'
])
param location string = 'eastus2'

@description('Owner contact used by cost and operational alerts. Replace the example address before any deployment.')
param ownerAlertEmail string = ''

@description('Monthly subscription budget in USD. This sends alerts only; it does not stop charges.')
@minValue(1)
@maxValue(50)
param subscriptionBudgetUsd int = 50

@description('Monthly resource group approval threshold in USD. Keep at or below the approved $45 gate.')
@minValue(1)
@maxValue(45)
param resourceGroupBudgetUsd int = 45

@description('Secure PostgreSQL bootstrap administrator password. Supply from a protected environment variable; never put it in source or a parameter file.')
@minLength(32)
@maxLength(128)
@secure()
param postgresqlAdminPassword string

@description('Whether to create the dashboard/API and private MCP apps. The local preflight requires an Azure-verified successful migration execution before this is enabled.')
param deployWorkloads bool = false

@description('Whether to create or retain the manual migration job. Keep enabled after its first deployment so later templates do not remove it.')
param deployMigrationJob bool = false

@description('Whether to expose the dashboard/API ingress publicly. Must remain false until the migration job has succeeded and Entra IDs are configured.')
param enableTraffic bool = false

@description('Short release identifier used as the Container Apps revision suffix.')
@minLength(6)
@maxLength(20)
param imageTag string = 'phase04-placeholder'

@sealed()
type ImageDigests = {
  @description('SHA-256 OCI digest for the agent API image.')
  @minLength(71)
  @maxLength(71)
  agent: string
  @description('SHA-256 OCI digest for the dashboard image.')
  @minLength(71)
  @maxLength(71)
  dashboard: string
  @description('SHA-256 OCI digest for the MCP image.')
  @minLength(71)
  @maxLength(71)
  mcp: string
}

@description('OCI image digests already pushed to the three ACR repositories. Pinning by digest prevents tag drift.')
param imageDigests ImageDigests = {
  agent: 'sha256:0000000000000000000000000000000000000000000000000000000000000000'
  dashboard: 'sha256:0000000000000000000000000000000000000000000000000000000000000000'
  mcp: 'sha256:0000000000000000000000000000000000000000000000000000000000000000'
}

@description('Entra SPA client GUID, used by backend validation and the frontend image build.')
param entraClientId string = '00000000-0000-0000-0000-000000000000'

@description('Entra API audience registered by an owner in a later approved activity.')
param entraAudience string = 'api://00000000-0000-0000-0000-000000000000'

@description('Comma-separated allowlist of Entra tenant GUIDs.')
param entraAllowedTenants string = '00000000-0000-0000-0000-000000000000'

@description('Delegated API scope required by the backend.')
param entraRequiredScope string = 'access_as_user'

@description('Key Vault secret names required before deploying workloads. These names contain no secret values.')
param secretNames object = {
  databaseUrl: 'database-url'
  rlsContextKey: 'rls-context-secret'
  geminiApiKey: 'gemini-api-key'
  mcpToken: 'mcp-token'
  postgresAdminUrl: 'postgres-admin-url'
  postgresMigrationUrl: 'postgres-migration-url'
  postgresAppPassword: 'postgres-app-password'
  postgresMigratorPassword: 'postgres-migrator-password'
}

@description('Monthly budget start date. Defaults to the first day of the current UTC month.')
param budgetStartDate string = utcNow('yyyy-MM-01')

var resourceTags = {
  project: 'trustrefund-ai'
  environment: environment
  owner: 'trustrefund-team'
  costCenter: 'product-demo'
  dataClass: 'synthetic'
  managedBy: 'bicep'
}

resource resourceGroup 'Microsoft.Resources/resourceGroups@2025-04-01' = {
  name: resourceGroupName
  location: location
  tags: resourceTags
}

module network './modules/network.bicep' = {
  name: 'trustrefund-network-${environment}'
  scope: resourceGroup
  params: {
    environment: environment
    location: location
    tags: resourceTags
  }
  dependsOn: [
    budgets
  ]
}

module security './modules/identity-security.bicep' = {
  name: 'trustrefund-security-${environment}'
  scope: resourceGroup
  params: {
    environment: environment
    location: location
    tags: resourceTags
    privateEndpointSubnetId: network.outputs.privateEndpointSubnetId
    privateDnsVaultZoneId: network.outputs.privateDnsVaultZoneId
  }
  dependsOn: [
    budgets
  ]
}

module observability './modules/observability.bicep' = {
  name: 'trustrefund-observability-${environment}'
  scope: resourceGroup
  params: {
    environment: environment
    location: location
    tags: resourceTags
    ownerAlertEmail: ownerAlertEmail
  }
  dependsOn: [
    budgets
  ]
}

module data './modules/postgres.bicep' = {
  name: 'trustrefund-postgres-${environment}'
  scope: resourceGroup
  params: {
    environment: environment
    location: location
    tags: resourceTags
    administratorPassword: postgresqlAdminPassword
    delegatedSubnetId: network.outputs.postgresSubnetId
    privateDnsZoneId: network.outputs.privateDnsPostgresZoneId
  }
  dependsOn: [
    budgets
  ]
}

module workloads './modules/container-apps.bicep' = if (deployWorkloads || deployMigrationJob) {
  name: 'trustrefund-workloads-${environment}'
  scope: resourceGroup
  params: {
    environment: environment
    location: location
    tags: resourceTags
    containerAppsSubnetId: network.outputs.containerAppsSubnetId
    acrName: security.outputs.acrName
    acrLoginServer: security.outputs.acrLoginServer
    keyVaultName: security.outputs.keyVaultName
    keyVaultUri: security.outputs.keyVaultUri
    runtimeIdentityId: security.outputs.runtimeIdentityId
    migrationIdentityId: security.outputs.migrationIdentityId
    mcpIdentityId: security.outputs.mcpIdentityId
    imagePullIdentityId: security.outputs.imagePullIdentityId
    imageTag: imageTag
    imageDigests: imageDigests
    appInsightsName: observability.outputs.appInsightsName
    logAnalyticsName: observability.outputs.workspaceName
    entraClientId: entraClientId
    entraAudience: entraAudience
    entraAllowedTenants: entraAllowedTenants
    entraRequiredScope: entraRequiredScope
    secretNames: secretNames
    enableTraffic: enableTraffic
    deployWorkloads: deployWorkloads
    deployMigrationJob: deployMigrationJob
  }
}

module postgresMonitoring './modules/monitoring-alerts.bicep' = {
  name: 'trustrefund-alerts-${environment}'
  scope: resourceGroup
  params: {
    environment: environment
    location: location
    tags: resourceTags
    postgresServerId: data.outputs.serverId
    actionGroupId: observability.outputs.actionGroupId
  }
}

module appMonitoring './modules/container-app-alerts.bicep' = if (deployWorkloads) {
  name: 'trustrefund-container-alerts-${environment}'
  scope: resourceGroup
  params: {
    environment: environment
    location: location
    tags: resourceTags
    dashboardAppId: workloads!.outputs.dashboardAppId
    mcpAppId: workloads!.outputs.mcpAppId
    actionGroupId: observability.outputs.actionGroupId
  }
}

module budgets './modules/budgets.bicep' = {
  name: 'trustrefund-budgets-${environment}'
  scope: subscription()
  params: {
    environment: environment
    resourceGroupName: resourceGroupName
    subscriptionBudgetUsd: subscriptionBudgetUsd
    resourceGroupBudgetUsd: resourceGroupBudgetUsd
    ownerAlertEmail: ownerAlertEmail
    budgetStartDate: budgetStartDate
  }
  dependsOn: [
    resourceGroup
  ]
}

output resourceGroupId string = resourceGroup.id
output resourceGroupName string = resourceGroup.name
output location string = location
output acrName string = security.outputs.acrName
output keyVaultName string = security.outputs.keyVaultName
output postgresFqdn string = data.outputs.fqdn
output containerAppsEnvironmentName string = (deployWorkloads || deployMigrationJob) ? workloads!.outputs.environmentName : ''
output dashboardUrl string = deployWorkloads && enableTraffic ? workloads!.outputs.dashboardUrl : ''
