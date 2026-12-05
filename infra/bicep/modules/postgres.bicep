targetScope = 'resourceGroup'

param environment string
param location string
param tags object
@secure()
param administratorPassword string
param delegatedSubnetId string
param privateDnsZoneId string

var suffix = uniqueString(subscription().id, resourceGroup().id)
var serverName = 'psql-trustrefund-${environment}-${suffix}'

resource postgres 'Microsoft.DBforPostgreSQL/flexibleServers@2025-08-01' = {
  name: serverName
  location: location
  tags: tags
  sku: {
    name: 'Standard_B1ms'
    tier: 'Burstable'
  }
  properties: {
    administratorLogin: 'trustrefundadmin'
    administratorLoginPassword: administratorPassword
    version: '16'
    authConfig: {
      activeDirectoryAuth: 'Disabled'
      passwordAuth: 'Enabled'
    }
    backup: {
      backupRetentionDays: 7
      geoRedundantBackup: 'Disabled'
    }
    highAvailability: {
      mode: 'Disabled'
    }
    network: {
      delegatedSubnetResourceId: delegatedSubnetId
      privateDnsZoneArmResourceId: privateDnsZoneId
    }
    storage: {
      autoGrow: 'Disabled'
      storageSizeGB: 32
      tier: 'P4'
      type: 'Premium_LRS'
    }
  }
}

resource postgresDatabase 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2025-08-01' = {
  parent: postgres
  name: 'trustrefund'
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
}

resource extensionsAllowlist 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2025-08-01' = {
  parent: postgres
  name: 'azure.extensions'
  properties: {
    value: 'pgcrypto'
    source: 'user-override'
  }
}

resource requireTls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2025-08-01' = {
  parent: postgres
  name: 'require_secure_transport'
  properties: {
    value: 'on'
    source: 'user-override'
  }
}

output serverName string = postgres.name
output serverId string = postgres.id
output fqdn string = postgres.properties.fullyQualifiedDomainName
output databaseName string = postgresDatabase.name
output sku string = postgres.sku.name
output privateNetworkOnly bool = true
