# Re-enables storage public network access (gets disabled by Azure Policy)
# and restarts the function apps so they can re-mount WEBSITE_RUN_FROM_PACKAGE.
param(
    [string]$StorageAccount = "stai-demo6lkh37pzfa",
    [string]$ResourceGroup = "rg-ai-demo-demo-centralus",
    [string[]]$FunctionApps = @("func-ai-demo-data-demo", "func-ai-demo-chat-demo")
)

Write-Host "Enabling public network access on $StorageAccount..."
az storage account update -n $StorageAccount -g $ResourceGroup --public-network-access Enabled -o none

foreach ($app in $FunctionApps) {
    Write-Host "Restarting $app..."
    az functionapp restart -n $app -g $ResourceGroup -o none
}

Write-Host "Done. Wait ~60s for cold start."
