.\scripts\deploy.ps1 `
  -Location "eastus2" `
  -EnvironmentName "demo" `
  -FoundryProjectEndpoint "https://foundry-cgfs-dev-eastus.services.ai.azure.com/api/projects/cgfs-data-chat" `
  -FoundryClassificationModel "gpt-5-mini" `
  -FoundryResourceId "/subscriptions/<sub>/resourceGroups/rg-ai-demo/providers/Microsoft.CognitiveServices/accounts/wiai-demo"
