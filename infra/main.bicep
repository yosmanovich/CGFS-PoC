// aidemo AI Reporting Platform — Azure Infrastructure
// Deploys: Static Web App, 2x Function Apps, Storage, Cosmos DB, Key Vault, App Insights

targetScope = 'resourceGroup'

@description('Short environment name used as suffix for all resources')
@minLength(2)
@maxLength(10)
param environmentName string

@description('Azure region for all resources')
param location string = resourceGroup().location

@description('Azure AI Foundry project endpoint URL')
param foundryProjectEndpoint string

@description('Model deployment name for classification')
param foundryClassificationModel string = 'gpt-5-mini'

@description('Foundry credential mode')
@allowed(['azurecli', 'default', 'managedidentity'])
param foundryCredentialMode string = 'managedidentity'

@description('Foundry agent name (optional)')
param foundryAgentName string = 'aidemo-mvp-chat-agent'

@description('Azure region for Static Web App (must support SWA)')
param staticWebAppLocation string = 'eastus2'

@description('Full role definition resource ID for managed identity Key Vault secret access')
param keyVaultRoleDefinitionId string = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')

@description('Full role definition resource ID for managed identity blob access')
param storageBlobRoleDefinitionId string = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b')

@description('Full role definition resource ID for managed identity queue access')
param storageQueueRoleDefinitionId string = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '974c5e8b-45b9-4653-ba55-5f855dd0fb88')

@description('Full role definition resource ID for managed identity storage account management')
param storageAccountRoleDefinitionId string = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '17d1049b-9a84-46fb-8f53-869881c3d3ab')

// Naming
var suffix = toLower(environmentName)
var uniqueSuffix = uniqueString(resourceGroup().id, suffix)
var storageAccountName = 'staidemo${take(uniqueSuffix, 10)}'
var keyVaultName = 'kv-aidemo-${take(uniqueSuffix, 8)}'
var globalNameSuffix = take(uniqueSuffix, 6)
var cosmosAccountName = 'cosmos-aidemo-${suffix}-${globalNameSuffix}'
var chatFunctionAppName = 'func-aidemo-chat-${suffix}-${globalNameSuffix}'
var dataFunctionAppName = 'func-aidemo-data-${suffix}-${globalNameSuffix}'
var staticWebAppName = 'swa-aidemo-${suffix}-${globalNameSuffix}'
var appInsightsName = 'ai-aidemo-${suffix}'
var logAnalyticsName = 'log-aidemo-${suffix}'
var chatPlanName = 'plan-aidemo-chat-${suffix}'
var dataPlanName = 'plan-aidemo-data-${suffix}'
var managedIdentityName = 'id-aidemo-${suffix}'

// User-assigned managed identity for Foundry access
resource managedIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: managedIdentityName
  location: location
}

// Log Analytics workspace
resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logAnalyticsName
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
  }
}

// Application Insights
resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

// Storage Account (Functions runtime + sample data blobs)
resource storageAccount 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    supportsHttpsTrafficOnly: true
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: true
  }
}

// Blob service + data container
resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storageAccount
  name: 'default'
}

resource dataContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'data-files'
  properties: {
    publicAccess: 'None'
  }
}

// Separate package containers prevent one Function App deployment replacing the other.
resource dataDeploymentContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'deployment-data'
  properties: {
    publicAccess: 'None'
  }
}

resource chatDeploymentContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'deployment-chat'
  properties: {
    publicAccess: 'None'
  }
}

// Cosmos DB (serverless, for conversation history)
resource cosmosAccount 'Microsoft.DocumentDB/databaseAccounts@2024-05-15' = {
  name: cosmosAccountName
  location: location
  kind: 'GlobalDocumentDB'
  properties: {
    databaseAccountOfferType: 'Standard'
    locations: [
      {
        locationName: location
        failoverPriority: 0
      }
    ]
    capabilities: [
      {
        name: 'EnableServerless'
      }
    ]
    consistencyPolicy: {
      defaultConsistencyLevel: 'Session'
    }
  }
}

resource cosmosDatabase 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases@2024-05-15' = {
  parent: cosmosAccount
  name: 'chatdb'
  properties: {
    resource: {
      id: 'chatdb'
    }
  }
}

resource cosmosContainer 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2024-05-15' = {
  parent: cosmosDatabase
  name: 'conversations'
  properties: {
    resource: {
      id: 'conversations'
      partitionKey: {
        paths: ['/conversationId']
        kind: 'Hash'
      }
    }
  }
}

// Key Vault
resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  properties: {
    sku: {
      family: 'A'
      name: 'standard'
    }
    tenantId: subscription().tenantId
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
  }
}

// Store Cosmos connection string in Key Vault
resource cosmosKeySecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'cosmos-key'
  properties: {
    value: cosmosAccount.listKeys().primaryMasterKey
  }
}

resource storageConnectionSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'storage-connection'
  properties: {
    value: storageConnectionString
  }
}

// Direct connection string — required for AzureWebJobsStorage on Consumption plans (Key Vault refs not supported)
var storageConnectionString = 'DefaultEndpointsProtocol=https;AccountName=${storageAccount.name};AccountKey=${storageAccount.listKeys().keys[0].value};EndpointSuffix=${environment().suffixes.storage}'

resource kvRoleAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(keyVault.id, managedIdentity.id, keyVaultRoleDefinitionId)
  scope: keyVault
  properties: {
    roleDefinitionId: keyVaultRoleDefinitionId
    principalId: managedIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource storageRoleAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storageAccount.id, managedIdentity.id, storageBlobRoleDefinitionId)
  scope: storageAccount
  properties: {
    roleDefinitionId: storageBlobRoleDefinitionId
    principalId: managedIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource storageQueueRoleAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storageAccount.id, managedIdentity.id, storageQueueRoleDefinitionId)
  scope: storageAccount
  properties: {
    roleDefinitionId: storageQueueRoleDefinitionId
    principalId: managedIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource storageAccountRoleAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storageAccount.id, managedIdentity.id, storageAccountRoleDefinitionId)
  scope: storageAccount
  properties: {
    roleDefinitionId: storageAccountRoleDefinitionId
    principalId: managedIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// App Service Plan for chat_api — Flex Consumption (FC1) for sub-second cold start
resource chatPlan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: chatPlanName
  location: location
  kind: 'functionapp'
  sku: {
    name: 'FC1'
    tier: 'FlexConsumption'
  }
  properties: {
    reserved: true
  }
}

// App Service Plan for data_tool_api — Flex Consumption (FC1)
resource dataPlan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: dataPlanName
  location: location
  kind: 'functionapp'
  sku: {
    name: 'FC1'
    tier: 'FlexConsumption'
  }
  properties: {
    reserved: true
  }
}

// Data Tool Function App — Flex Consumption with 1 always-ready instance (eliminates cold start)
resource dataFunctionApp 'Microsoft.Web/sites@2024-04-01' = {
  name: dataFunctionAppName
  location: location
  kind: 'functionapp,linux'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${managedIdentity.id}': {}
    }
  }
  properties: {
    serverFarmId: dataPlan.id
    httpsOnly: true
    keyVaultReferenceIdentity: managedIdentity.id
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storageAccount.properties.primaryEndpoints.blob}${dataDeploymentContainer.name}'
          authentication: {
            type: 'UserAssignedIdentity'
            userAssignedIdentityResourceId: managedIdentity.id
          }
        }
      }
      scaleAndConcurrency: {
        maximumInstanceCount: 40
        instanceMemoryMB: 2048
        alwaysReady: [
          {
            name: 'http'
            instanceCount: 1
          }
        ]
      }
      runtime: {
        name: 'python'
        version: '3.11'
      }
    }
    siteConfig: {
      appSettings: [
        { name: 'AzureWebJobsStorage__accountName', value: storageAccount.name }
        { name: 'AzureWebJobsStorage__credential', value: 'managedidentity' }
        { name: 'AzureWebJobsStorage__clientId', value: managedIdentity.properties.clientId }
        { name: 'APPINSIGHTS_INSTRUMENTATIONKEY', value: appInsights.properties.InstrumentationKey }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
        { name: 'AZURE_STORAGE_CONNECTION_STRING', value: '@Microsoft.KeyVault(VaultName=${keyVault.name};SecretName=storage-connection)' }
        { name: 'AZURE_STORAGE_CONTAINER', value: 'data-files' }
        { name: 'AZURE_STORAGE_BLOB_NAME', value: 'invoices.json' }
        { name: 'AZURE_CLIENT_ID', value: managedIdentity.properties.clientId }
      ]
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      cors: {
        allowedOrigins: [
          'https://${staticWebApp.properties.defaultHostname}'
        ]
      }
    }
  }
}

// Chat API Function App — Flex Consumption with 1 always-ready instance
resource chatFunctionApp 'Microsoft.Web/sites@2024-04-01' = {
  name: chatFunctionAppName
  location: location
  kind: 'functionapp,linux'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${managedIdentity.id}': {}
    }
  }
  properties: {
    serverFarmId: chatPlan.id
    httpsOnly: true
    keyVaultReferenceIdentity: managedIdentity.id
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storageAccount.properties.primaryEndpoints.blob}${chatDeploymentContainer.name}'
          authentication: {
            type: 'UserAssignedIdentity'
            userAssignedIdentityResourceId: managedIdentity.id
          }
        }
      }
      scaleAndConcurrency: {
        maximumInstanceCount: 40
        instanceMemoryMB: 2048
        alwaysReady: [
          {
            name: 'http'
            instanceCount: 1
          }
        ]
      }
      runtime: {
        name: 'python'
        version: '3.11'
      }
    }
    siteConfig: {
      appSettings: [
        { name: 'AzureWebJobsStorage__accountName', value: storageAccount.name }
        { name: 'AzureWebJobsStorage__credential', value: 'managedidentity' }
        { name: 'AzureWebJobsStorage__clientId', value: managedIdentity.properties.clientId }
        { name: 'APPINSIGHTS_INSTRUMENTATIONKEY', value: appInsights.properties.InstrumentationKey }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
        { name: 'FOUNDRY_ORCHESTRATION_MODE', value: 'sync' }
        { name: 'FOUNDRY_INTENT_MODE', value: 'agent_native' }
        { name: 'FOUNDRY_CREDENTIAL_MODE', value: foundryCredentialMode }
        { name: 'FOUNDRY_PROJECT_ENDPOINT', value: foundryProjectEndpoint }
        { name: 'FOUNDRY_CLASSIFICATION_MODEL', value: foundryClassificationModel }
        { name: 'FOUNDRY_AGENT_NAME', value: foundryAgentName }
        { name: 'FOUNDRY_API_VERSION', value: '2024-10-21' }
        { name: 'COSMOS_ENDPOINT', value: cosmosAccount.properties.documentEndpoint }
        { name: 'COSMOS_KEY', value: '@Microsoft.KeyVault(VaultName=${keyVault.name};SecretName=cosmos-key)' }
        { name: 'COSMOS_DATABASE', value: 'chatdb' }
        { name: 'COSMOS_CONTAINER', value: 'conversations' }
        { name: 'DATA_TOOL_VOUCHER_SEARCH_URL', value: 'https://${dataFunctionApp.properties.defaultHostName}/api/voucher-search' }
        { name: 'DATA_TOOL_VOUCHER_GET_URL', value: 'https://${dataFunctionApp.properties.defaultHostName}/api/voucher-get' }
        { name: 'DATA_TOOL_VOUCHER_PROFILE_URL', value: 'https://${dataFunctionApp.properties.defaultHostName}/api/voucher-profile' }
        { name: 'DATA_TOOL_VOUCHER_ANALYZE_URL', value: 'https://${dataFunctionApp.properties.defaultHostName}/api/voucher-analyze' }
        { name: 'DATA_TOOL_VOUCHER_DASHBOARD_URL', value: 'https://${dataFunctionApp.properties.defaultHostName}/api/voucher-dashboard' }
        { name: 'DATA_TOOL_INVOICE_SEARCH_URL', value: 'https://${dataFunctionApp.properties.defaultHostName}/api/invoice-search' }
        { name: 'DATA_TOOL_ATTACHMENTS_URL', value: 'https://${dataFunctionApp.properties.defaultHostName}/api/attachments' }
        { name: 'AZURE_CLIENT_ID', value: managedIdentity.properties.clientId }
      ]
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      cors: {
        allowedOrigins: [
          'https://${staticWebApp.properties.defaultHostname}'
        ]
      }
    }
  }
}

// Static Web App (frontend)
resource staticWebApp 'Microsoft.Web/staticSites@2023-12-01' = {
  name: staticWebAppName
  location: staticWebAppLocation
  sku: {
    name: 'Free'
    tier: 'Free'
  }
  properties: {
    stagingEnvironmentPolicy: 'Disabled'
    allowConfigFileUpdates: true
    buildProperties: {
      appLocation: '/'
      outputLocation: 'dist'
    }
  }
}

// Outputs used by deployment script
output resourceGroupName string = resourceGroup().name
output staticWebAppName string = staticWebApp.name
output staticWebAppUrl string = 'https://${staticWebApp.properties.defaultHostname}'
output chatFunctionAppName string = chatFunctionApp.name
output chatApiUrl string = 'https://${chatFunctionApp.properties.defaultHostName}'
output dataFunctionAppName string = dataFunctionApp.name
output dataApiUrl string = 'https://${dataFunctionApp.properties.defaultHostName}'
output storageAccountName string = storageAccount.name
output keyVaultName string = keyVault.name
output cosmosAccountName string = cosmosAccount.name
output managedIdentityPrincipalId string = managedIdentity.properties.principalId
output managedIdentityClientId string = managedIdentity.properties.clientId
output managedIdentityResourceId string = managedIdentity.id
output appInsightsName string = appInsights.name
