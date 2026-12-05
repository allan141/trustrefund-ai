targetScope = 'subscription'

param environment string
param resourceGroupName string
@minValue(1)
@maxValue(50)
param subscriptionBudgetUsd int
@minValue(1)
@maxValue(45)
param resourceGroupBudgetUsd int
param ownerAlertEmail string
param budgetStartDate string

var budgetNotifications = {
  Actual50: {
    enabled: true
    operator: 'GreaterThan'
    threshold: 50
    thresholdType: 'Actual'
    contactEmails: [ ownerAlertEmail ]
    locale: 'en-us'
  }
  Actual80: {
    enabled: true
    operator: 'GreaterThan'
    threshold: 80
    thresholdType: 'Actual'
    contactEmails: [ ownerAlertEmail ]
    locale: 'en-us'
  }
  Actual100: {
    enabled: true
    operator: 'GreaterThan'
    threshold: 100
    thresholdType: 'Actual'
    contactEmails: [ ownerAlertEmail ]
    locale: 'en-us'
  }
  Forecast80: {
    enabled: true
    operator: 'GreaterThan'
    threshold: 80
    thresholdType: 'Forecasted'
    contactEmails: [ ownerAlertEmail ]
    locale: 'en-us'
  }
  Forecast100: {
    enabled: true
    operator: 'GreaterThan'
    threshold: 100
    thresholdType: 'Forecasted'
    contactEmails: [ ownerAlertEmail ]
    locale: 'en-us'
  }
}

resource subscriptionBudget 'Microsoft.Consumption/budgets@2023-11-01' = {
  name: 'trustrefund-${environment}-subscription-monthly'
  properties: {
    category: 'Cost'
    amount: subscriptionBudgetUsd
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: budgetStartDate
      endDate: '2037-12-31T23:59:59Z'
    }
    notifications: budgetNotifications
  }
}

resource environmentBudget 'Microsoft.Consumption/budgets@2023-11-01' = {
  name: 'trustrefund-${environment}-resourcegroup-monthly'
  properties: {
    category: 'Cost'
    amount: resourceGroupBudgetUsd
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: budgetStartDate
      endDate: '2037-12-31T23:59:59Z'
    }
    filter: {
      dimensions: {
        name: 'ResourceGroupName'
        operator: 'In'
        values: [
          resourceGroupName
        ]
      }
    }
    notifications: budgetNotifications
  }
}
