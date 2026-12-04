# Regenerates the WEBSITE_RUN_FROM_PACKAGE SAS URLs on both function apps.
# Use when functions return 503 and the chat/data zip SAS has expired.
param(
    [string]$ResourceGroup = "rg-ai-demo-demo-centralus",
    [string]$StorageAccount = "stai-demo6lkh37pzfa",
    [string]$ChatApp = "func-ai-demo-chat-demo",
    [string]$DataApp = "func-ai-demo-data-demo",
    [int]$ExpiryDays = 7
)

$ErrorActionPreference = "Stop"

if ($ExpiryDays -gt 7) {
    Write-Warning "User-delegation SAS is capped at 7 days; clamping ExpiryDays to 7."
    $ExpiryDays = 7
}

Write-Host "[1/5] Enabling storage public access..." -ForegroundColor Cyan
az storage account update -n $StorageAccount -g $ResourceGroup --public-network-access Enabled -o none

$expiry = (Get-Date).ToUniversalTime().AddDays($ExpiryDays).ToString("yyyy-MM-ddTHH:mm:ssZ")
Write-Host "[2/5] Generating user-delegation SAS (expires $expiry)..." -ForegroundColor Cyan
# Account uses allowSharedKeyAccess=false, so we must use a user-delegation SAS (Entra-signed).
# Caller needs Storage Blob Data Reader (or higher) on the container.
$chatSas = az storage blob generate-sas --account-name $StorageAccount --container-name data-files --name deploy/chat_api.zip --permissions r --expiry $expiry --https-only --auth-mode login --as-user -o tsv
$dataSas = az storage blob generate-sas --account-name $StorageAccount --container-name data-files --name deploy/data_tool_api.zip --permissions r --expiry $expiry --https-only --auth-mode login --as-user -o tsv

if (-not $chatSas -or -not $dataSas) {
    throw "Failed to generate SAS. Ensure the signed-in user has 'Storage Blob Data Reader' on container 'data-files'."
}

$chatUrl = "https://$StorageAccount.blob.core.windows.net/data-files/deploy/chat_api.zip?$chatSas"
$dataUrl = "https://$StorageAccount.blob.core.windows.net/data-files/deploy/data_tool_api.zip?$dataSas"

Write-Host "[3/5] Verifying SAS URLs..." -ForegroundColor Cyan
foreach ($u in @($chatUrl, $dataUrl)) {
    try {
        $r = Invoke-WebRequest -Uri $u -Method Head -UseBasicParsing -TimeoutSec 20
        Write-Host "  OK $($r.StatusCode) $($u.Split('?')[0])"
    } catch {
        throw "SAS verification failed for $($u.Split('?')[0]): $($_.Exception.Message)"
    }
}

Write-Host "[4/5] Updating function app settings..." -ForegroundColor Cyan
# Pass via JSON file so the ampersands in the SAS aren't interpreted by cmd.exe.
$chatPayload = ConvertTo-Json @(@{ name = 'WEBSITE_RUN_FROM_PACKAGE'; value = $chatUrl; slotSetting = $false })
$dataPayload = ConvertTo-Json @(@{ name = 'WEBSITE_RUN_FROM_PACKAGE'; value = $dataUrl; slotSetting = $false })
$chatFile = Join-Path ([IO.Path]::GetTempPath()) "chat-sas.json"
$dataFile = Join-Path ([IO.Path]::GetTempPath()) "data-sas.json"
Set-Content -Path $chatFile -Value $chatPayload -Encoding utf8
Set-Content -Path $dataFile -Value $dataPayload -Encoding utf8
az functionapp config appsettings set -g $ResourceGroup -n $ChatApp --settings "@$chatFile" -o none
az functionapp config appsettings set -g $ResourceGroup -n $DataApp --settings "@$dataFile" -o none
Remove-Item $chatFile, $dataFile -ErrorAction SilentlyContinue

Write-Host "[5/5] Restarting function apps..." -ForegroundColor Cyan
az functionapp restart -n $ChatApp -g $ResourceGroup -o none
az functionapp restart -n $DataApp -g $ResourceGroup -o none

Write-Host "Done. Wait ~60s for cold start, then test." -ForegroundColor Green
