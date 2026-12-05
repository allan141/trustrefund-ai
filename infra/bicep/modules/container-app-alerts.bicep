targetScope = 'resourceGroup'

param environment string
param location string
param tags object
param dashboardAppId string
param mcpAppId string
param actionGroupId string

var action = [
  {
    actionGroupId: actionGroupId
    webHookProperties: {}
  }
]

resource dashboardHttp5xxAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'ma-trustrefund-dashboard-http5xx-${environment}'
  location: 'global'
  tags: tags
  properties: {
    description: 'Dashboard and API Container App returned one or more HTTP 5xx responses in the evaluation window.'
    severity: 2
    enabled: true
    autoMitigate: true
    evaluationFrequency: 'PT1M'
    windowSize: 'PT5M'
    scopes: [ dashboardAppId ]
    targetResourceType: 'Microsoft.App/containerApps'
    targetResourceRegion: location
    actions: action
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'Http5xxResponses'
          criterionType: 'StaticThresholdCriterion'
          metricNamespace: 'Microsoft.App/containerapps'
          metricName: 'Requests'
          operator: 'GreaterThan'
          threshold: 0
          timeAggregation: 'Total'
          dimensions: [
            {
              name: 'statusCodeCategory'
              operator: 'Include'
              values: [ '5xx' ]
            }
          ]
          skipMetricValidation: false
        }
      ]
    }
  }
}

resource mcpRestartAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'ma-trustrefund-mcp-restarts-${environment}'
  location: 'global'
  tags: tags
  properties: {
    description: 'MCP simulator container restart count increased; inspect availability and configuration.'
    severity: 2
    enabled: true
    autoMitigate: false
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    scopes: [ mcpAppId ]
    targetResourceType: 'Microsoft.App/containerApps'
    targetResourceRegion: location
    actions: action
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'McpRestarts'
          criterionType: 'StaticThresholdCriterion'
          metricNamespace: 'Microsoft.App/containerapps'
          metricName: 'RestartCount'
          operator: 'GreaterThan'
          threshold: 0
          timeAggregation: 'Maximum'
          dimensions: []
          skipMetricValidation: false
        }
      ]
    }
  }
}
