targetScope = 'resourceGroup'

param environment string
param location string
param tags object
param ownerAlertEmail string

var suffix = uniqueString(subscription().id, resourceGroup().id)
var workspaceName = 'law-trustrefund-${environment}-${suffix}'
var appInsightsName = 'appi-trustrefund-${environment}-${suffix}'
var actionGroupName = 'ag-trustrefund-${environment}'

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: workspaceName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    workspaceCapping: {
      dailyQuotaGb: json('0.1')
    }
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
      searchVersion: 1
    }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  kind: 'web'
  tags: tags
  properties: {
    Application_Type: 'web'
    Flow_Type: 'Bluefield'
    IngestionMode: 'LogAnalytics'
    WorkspaceResourceId: logAnalytics.id
    RetentionInDays: 30
    SamplingPercentage: 100
    DisableLocalAuth: false
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: actionGroupName
  location: 'global'
  tags: tags
  properties: {
    groupShortName: 'trustrefund'
    enabled: true
    emailReceivers: [
      {
        name: 'owner-email'
        emailAddress: ownerAlertEmail
        useCommonAlertSchema: true
      }
    ]
  }
}

output workspaceName string = logAnalytics.name
output workspaceId string = logAnalytics.id
output appInsightsName string = appInsights.name
output actionGroupId string = actionGroup.id
