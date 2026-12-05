targetScope = 'resourceGroup'

param environment string
param location string
param tags object
param containerAppsSubnetId string
param acrName string
param acrLoginServer string
param keyVaultName string
param keyVaultUri string
param runtimeIdentityId string
param migrationIdentityId string
param mcpIdentityId string
param imagePullIdentityId string
param imageTag string
param imageDigests object
param appInsightsName string
param logAnalyticsName string
param entraClientId string
param entraAudience string
param entraAllowedTenants string
param entraRequiredScope string
param secretNames object
param enableTraffic bool
param deployWorkloads bool
param deployMigrationJob bool

var suffix = uniqueString(subscription().id, resourceGroup().id)
var appEnvironmentName = 'cae-trustrefund-${environment}-${suffix}'
var dashboardAppName = 'ca-trustrefund-${environment}'
var mcpAppName = 'ca-trustrefund-mcp-${environment}'
var migrationJobName = 'caj-trustrefund-migrate-${environment}'
var keyVaultSecretUserRoleId = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logAnalyticsName
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' existing = {
  name: appInsightsName
}

resource runtimeIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: last(split(runtimeIdentityId, '/'))
}

resource migrationIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: last(split(migrationIdentityId, '/'))
}

resource mcpIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: last(split(mcpIdentityId, '/'))
}

resource keyVault 'Microsoft.KeyVault/vaults@2025-05-01' existing = {
  name: keyVaultName
}

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = {
  name: acrName
}

resource dbUrlSecret 'Microsoft.KeyVault/vaults/secrets@2025-05-01' existing = {
  parent: keyVault
  name: secretNames.databaseUrl
}
resource rlsSecret 'Microsoft.KeyVault/vaults/secrets@2025-05-01' existing = {
  parent: keyVault
  name: secretNames.rlsContextKey
}
resource geminiSecret 'Microsoft.KeyVault/vaults/secrets@2025-05-01' existing = {
  parent: keyVault
  name: secretNames.geminiApiKey
}
resource mcpTokenSecret 'Microsoft.KeyVault/vaults/secrets@2025-05-01' existing = {
  parent: keyVault
  name: secretNames.mcpToken
}
resource postgresAdminUrlSecret 'Microsoft.KeyVault/vaults/secrets@2025-05-01' existing = {
  parent: keyVault
  name: secretNames.postgresAdminUrl
}
resource postgresMigrationUrlSecret 'Microsoft.KeyVault/vaults/secrets@2025-05-01' existing = {
  parent: keyVault
  name: secretNames.postgresMigrationUrl
}
resource postgresAppPasswordSecret 'Microsoft.KeyVault/vaults/secrets@2025-05-01' existing = {
  parent: keyVault
  name: secretNames.postgresAppPassword
}
resource postgresMigratorPasswordSecret 'Microsoft.KeyVault/vaults/secrets@2025-05-01' existing = {
  parent: keyVault
  name: secretNames.postgresMigratorPassword
}

resource runtimeDbUrlGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployWorkloads) {
  name: guid(dbUrlSecret.id, runtimeIdentity.id, keyVaultSecretUserRoleId)
  scope: dbUrlSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: runtimeIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}
resource runtimeRlsGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployWorkloads) {
  name: guid(rlsSecret.id, runtimeIdentity.id, keyVaultSecretUserRoleId)
  scope: rlsSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: runtimeIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}
resource runtimeGeminiGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployWorkloads) {
  name: guid(geminiSecret.id, runtimeIdentity.id, keyVaultSecretUserRoleId)
  scope: geminiSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: runtimeIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}
resource runtimeMcpGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployWorkloads) {
  name: guid(mcpTokenSecret.id, runtimeIdentity.id, keyVaultSecretUserRoleId)
  scope: mcpTokenSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: runtimeIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}
resource mcpTokenGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployWorkloads) {
  name: guid(mcpTokenSecret.id, mcpIdentity.id, keyVaultSecretUserRoleId)
  scope: mcpTokenSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: mcpIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}
resource migrationAdminUrlGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployMigrationJob) {
  name: guid(postgresAdminUrlSecret.id, migrationIdentity.id, keyVaultSecretUserRoleId)
  scope: postgresAdminUrlSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: migrationIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}
resource migrationUrlGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployMigrationJob) {
  name: guid(postgresMigrationUrlSecret.id, migrationIdentity.id, keyVaultSecretUserRoleId)
  scope: postgresMigrationUrlSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: migrationIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}
resource migrationAppPasswordGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployMigrationJob) {
  name: guid(postgresAppPasswordSecret.id, migrationIdentity.id, keyVaultSecretUserRoleId)
  scope: postgresAppPasswordSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: migrationIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}
resource migrationMigratorPasswordGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployMigrationJob) {
  name: guid(postgresMigratorPasswordSecret.id, migrationIdentity.id, keyVaultSecretUserRoleId)
  scope: postgresMigratorPasswordSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: migrationIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}
resource migrationRlsGrant 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployMigrationJob) {
  name: guid(rlsSecret.id, migrationIdentity.id, keyVaultSecretUserRoleId)
  scope: rlsSecret
  properties: {
    roleDefinitionId: keyVaultSecretUserRoleId
    principalId: migrationIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource containerAppsEnvironment 'Microsoft.App/managedEnvironments@2025-01-01' = {
  name: appEnvironmentName
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalytics.properties.customerId
        sharedKey: logAnalytics.listKeys().primarySharedKey
      }
    }
    vnetConfiguration: {
      infrastructureSubnetId: containerAppsSubnetId
      internal: false
    }
    zoneRedundant: false
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
        minimumCount: 0
        maximumCount: 1
      }
    ]
  }
}

var dashboardOrigin = 'https://${dashboardAppName}.${containerAppsEnvironment.properties.defaultDomain}'

resource dashboardApp 'Microsoft.App/containerApps@2025-01-01' = if (deployWorkloads) {
  name: dashboardAppName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${runtimeIdentityId}': {}
      '${imagePullIdentityId}': {}
    }
  }
  properties: {
    managedEnvironmentId: containerAppsEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      registries: [
        {
          server: acrLoginServer
          identity: imagePullIdentityId
        }
      ]
      secrets: [
        {
          name: 'database-url'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.databaseUrl}'
          identity: runtimeIdentityId
        }
        {
          name: 'rls-context-secret'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.rlsContextKey}'
          identity: runtimeIdentityId
        }
        {
          name: 'gemini-api-key'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.geminiApiKey}'
          identity: runtimeIdentityId
        }
        {
          name: 'mcp-token'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.mcpToken}'
          identity: runtimeIdentityId
        }
      ]
      ingress: {
        external: enableTraffic
        targetPort: 8080
        transport: 'auto'
        allowInsecure: false
      }
    }
    template: {
      revisionSuffix: imageTag
      containers: [
        {
          name: 'dashboard'
          image: '${acrLoginServer}/trustrefund-dashboard@${imageDigests.dashboard}'
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
          env: [
            {
              name: 'TRUSTREFUND_API_HOST'
              value: 'localhost'
            }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/'
                port: 8080
                scheme: 'HTTP'
              }
              periodSeconds: 30
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
        }
        {
          name: 'agent'
          image: '${acrLoginServer}/trustrefund-agent@${imageDigests.agent}'
          resources: {
            cpu: json('0.75')
            memory: '1.5Gi'
          }
          env: [
            {
              name: 'TRUSTREFUND_ENVIRONMENT'
              value: environment == 'prod' ? 'production' : (environment == 'staging' ? 'staging' : 'development')
            }
            {
              name: 'TRUSTREFUND_AUTH_MODE'
              value: environment == 'dev' ? 'local' : 'entra'
            }
            {
              name: 'TRUSTREFUND_ENTRA_AUDIENCE'
              value: entraAudience
            }
            {
              name: 'TRUSTREFUND_ENTRA_CLIENT_ID'
              value: entraClientId
            }
            {
              name: 'TRUSTREFUND_ENTRA_ALLOWED_TENANTS'
              value: entraAllowedTenants
            }
            {
              name: 'TRUSTREFUND_ENTRA_REQUIRED_SCOPE'
              value: entraRequiredScope
            }
            {
              name: 'TRUSTREFUND_SECRET_PROVIDER'
              value: 'container-app'
            }
            {
              name: 'TRUSTREFUND_DATABASE_URL'
              secretRef: 'database-url'
            }
            {
              name: 'TRUSTREFUND_RLS_CONTEXT_SECRET'
              secretRef: 'rls-context-secret'
            }
            {
              name: 'GEMINI_API_KEY'
              secretRef: 'gemini-api-key'
            }
            {
              name: 'MCP_OPERADORA_TOKEN'
              secretRef: 'mcp-token'
            }
            {
              name: 'MCP_OPERADORA_URL'
              value: 'https://${mcpAppName}.${containerAppsEnvironment.properties.defaultDomain}/mcp'
            }
            {
              name: 'MCP_OPERADORA_DADOS'
              value: '/srv/scenarios'
            }
            {
              name: 'TRUSTREFUND_RUNTIME_KNOWLEDGE_DIRECTORY'
              value: '/srv/kb'
            }
            {
              name: 'TRUSTREFUND_RUNTIME_INDEX_DIRECTORY'
              value: '/srv/storage'
            }
            {
              name: 'TRUSTREFUND_SCHEMA_REVISION'
              value: '20261204_0003'
            }
            {
              name: 'TRUSTREFUND_DATABASE_POOL_SIZE'
              value: '4'
            }
            {
              name: 'TRUSTREFUND_CHECKPOINT_CONNECTION_LIMIT'
              value: '2'
            }
            {
              name: 'TRUSTREFUND_GEMINI_TIMEOUT_SECONDS'
              value: '30'
            }
            {
              name: 'TRUSTREFUND_MCP_TIMEOUT_SECONDS'
              value: '12'
            }
            {
              name: 'TRUSTREFUND_CORS_ORIGINS'
              value: dashboardOrigin
            }
            {
              name: 'TRUSTREFUND_OTEL_ENABLED'
              value: 'true'
            }
            {
              name: 'TRUSTREFUND_OTEL_SAMPLE_RATIO'
              value: '0.1'
            }
            {
              name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
              value: appInsights.properties.ConnectionString
            }
            {
              name: 'TRUSTREFUND_AZURE_KEY_VAULT_URL'
              value: keyVaultUri
            }
          ]
          probes: [
            {
              type: 'Startup'
              httpGet: {
                path: '/health/live'
                port: 8000
                scheme: 'HTTP'
              }
              periodSeconds: 5
              timeoutSeconds: 3
              failureThreshold: 24
            }
            {
              type: 'Liveness'
              httpGet: {
                path: '/health/live'
                port: 8000
                scheme: 'HTTP'
              }
              periodSeconds: 20
              timeoutSeconds: 3
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/health/ready'
                port: 8000
                scheme: 'HTTP'
              }
              periodSeconds: 10
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 2
        rules: [
          {
            name: 'http-concurrency'
            http: {
              metadata: {
                concurrentRequests: '20'
              }
            }
          }
        ]
      }
    }
  }
  dependsOn: [
    runtimeDbUrlGrant
    runtimeRlsGrant
    runtimeGeminiGrant
    runtimeMcpGrant
    acr
  ]
}

resource mcpApp 'Microsoft.App/containerApps@2025-01-01' = if (deployWorkloads) {
  name: mcpAppName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${mcpIdentityId}': {}
      '${imagePullIdentityId}': {}
    }
  }
  properties: {
    managedEnvironmentId: containerAppsEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      registries: [
        {
          server: acrLoginServer
          identity: imagePullIdentityId
        }
      ]
      secrets: [
        {
          name: 'mcp-token'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.mcpToken}'
          identity: mcpIdentityId
        }
      ]
      ingress: {
        external: false
        targetPort: 9000
        transport: 'auto'
        allowInsecure: false
      }
    }
    template: {
      revisionSuffix: imageTag
      containers: [
        {
          name: 'mcp-simulator'
          image: '${acrLoginServer}/trustrefund-mcp@${imageDigests.mcp}'
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
          env: [
            {
              name: 'MCP_OPERADORA_HOST'
              value: '0.0.0.0'
            }
            {
              name: 'MCP_OPERADORA_PORT'
              value: '9000'
            }
            {
              name: 'MCP_OPERADORA_DADOS'
              value: '/srv/scenarios'
            }
            {
              name: 'MCP_OPERADORA_TOKEN'
              secretRef: 'mcp-token'
            }
          ]
          probes: [
            {
              type: 'Liveness'
              tcpSocket: {
                port: 9000
              }
              periodSeconds: 30
              timeoutSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              tcpSocket: {
                port: 9000
              }
              periodSeconds: 10
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 1
        rules: [
          {
            name: 'internal-http-concurrency'
            http: {
              metadata: {
                concurrentRequests: '10'
              }
            }
          }
        ]
      }
    }
  }
  dependsOn: [
    mcpTokenGrant
    acr
  ]
}

resource migrationJob 'Microsoft.App/jobs@2025-01-01' = if (deployMigrationJob) {
  name: migrationJobName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${migrationIdentityId}': {}
      '${imagePullIdentityId}': {}
    }
  }
  properties: {
    environmentId: containerAppsEnvironment.id
    configuration: {
      triggerType: 'Manual'
      replicaTimeout: 1800
      replicaRetryLimit: 0
      manualTriggerConfig: {
        parallelism: 1
        replicaCompletionCount: 1
      }
      registries: [
        {
          server: acrLoginServer
          identity: imagePullIdentityId
        }
      ]
      secrets: [
        {
          name: 'postgres-admin-url'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.postgresAdminUrl}'
          identity: migrationIdentityId
        }
        {
          name: 'postgres-migration-url'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.postgresMigrationUrl}'
          identity: migrationIdentityId
        }
        {
          name: 'postgres-app-password'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.postgresAppPassword}'
          identity: migrationIdentityId
        }
        {
          name: 'postgres-migrator-password'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.postgresMigratorPassword}'
          identity: migrationIdentityId
        }
        {
          name: 'rls-context-secret'
          keyVaultUrl: '${keyVaultUri}secrets/${secretNames.rlsContextKey}'
          identity: migrationIdentityId
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'database-migration'
          image: '${acrLoginServer}/trustrefund-agent@${imageDigests.agent}'
          command: [
            '/bin/sh'
            '-c'
          ]
          args: [
            'python -m app.tools.prepare_database_roles && python -m app.tools.init_database'
          ]
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            {
              name: 'TRUSTREFUND_ADMIN_DATABASE_URL'
              secretRef: 'postgres-admin-url'
            }
            {
              name: 'TRUSTREFUND_MIGRATION_DATABASE_URL'
              secretRef: 'postgres-migration-url'
            }
            {
              name: 'TRUSTREFUND_APP_PASSWORD'
              secretRef: 'postgres-app-password'
            }
            {
              name: 'TRUSTREFUND_MIGRATOR_PASSWORD'
              secretRef: 'postgres-migrator-password'
            }
            {
              name: 'TRUSTREFUND_RLS_CONTEXT_SECRET'
              secretRef: 'rls-context-secret'
            }
            {
              name: 'TRUSTREFUND_SCHEMA_REVISION'
              value: '20261204_0003'
            }
            {
              name: 'TRUSTREFUND_SECRET_PROVIDER'
              value: 'container-app'
            }
            {
              name: 'TRUSTREFUND_ENVIRONMENT'
              value: 'production'
            }
          ]
        }
      ]
    }
  }
  dependsOn: [
    migrationAdminUrlGrant
    migrationUrlGrant
    migrationAppPasswordGrant
    migrationMigratorPasswordGrant
    migrationRlsGrant
    acr
  ]
}

output environmentName string = containerAppsEnvironment.name
output dashboardUrl string = deployWorkloads && enableTraffic ? 'https://${dashboardApp!.properties.configuration.ingress.fqdn}' : ''
output dashboardAppId string = deployWorkloads ? dashboardApp!.id : ''
output mcpAppId string = deployWorkloads ? mcpApp!.id : ''
output migrationJobName string = deployMigrationJob ? migrationJob!.name : ''
