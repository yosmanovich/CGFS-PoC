$env = "demo"
$location = "eastus2"
$rg = "rg-ai-demo"

az deployment group create `
  --resource-group $rg `
  --template-file infra/main.bicep `
  --parameters infra/main.bicepparam `
  --parameters environmentName=$env `
  --parameters location=$location `
  --parameters foundryProjectEndpoint="https://wiai-demo.services.ai.azure.com/api/projects/demo-project"