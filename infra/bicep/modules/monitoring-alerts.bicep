targetScope = 'resourceGroup'

param environment string
param location string
param tags object
param postgresServerId string
param actionGroupId string

var action = [
  {
    actionGroupId: actionGroupId
    webHookProperties: {}
  }
]

resource postgresAvailabilityAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'ma-trustrefund-postgres-availability-${environment}'
  location: 'global'
  tags: tags
  properties: {
    description: 'PostgreSQL Flexible Server availability fell below the healthy threshold.'
    severity: 1
    enabled: true
    autoMitigate: true
    evaluationFrequency: 'PT1M'
    windowSize: 'PT5M'
    scopes: [ postgresServerId ]
    targetResourceType: 'Microsoft.DBforPostgreSQL/flexibleServers'
    targetResourceRegion: location
    actions: action
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'DatabaseUnavailable'
          criterionType: 'StaticThresholdCriterion'
          metricNamespace: 'Microsoft.DBforPostgreSQL/flexibleServers'
          metricName: 'is_db_alive'
          operator: 'LessThan'
          threshold: 1
          timeAggregation: 'Average'
          dimensions: []
          skipMetricValidation: false
        }
      ]
    }
  }
}

resource postgresStorageAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'ma-trustrefund-postgres-storage-${environment}'
  location: 'global'
  tags: tags
  properties: {
    description: 'PostgreSQL Flexible Server storage usage exceeded 80 percent.'
    severity: 2
    enabled: true
    autoMitigate: true
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    scopes: [ postgresServerId ]
    targetResourceType: 'Microsoft.DBforPostgreSQL/flexibleServers'
    targetResourceRegion: location
    actions: action
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'StorageAbove80Percent'
          criterionType: 'StaticThresholdCriterion'
          metricNamespace: 'Microsoft.DBforPostgreSQL/flexibleServers'
          metricName: 'storage_percent'
          operator: 'GreaterThan'
          threshold: 80
          timeAggregation: 'Average'
          dimensions: []
          skipMetricValidation: false
        }
      ]
    }
  }
}
