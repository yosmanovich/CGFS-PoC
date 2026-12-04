<#
.SYNOPSIS
    Permanent managed-identity-based redeploy for the ai-demo Function Apps.

.DESCRIPTION
    The function apps run on Linux Consumption (Y1) with identity-based
    AzureWebJobsStorage. SAS-based WEBSITE_RUN_FROM_PACKAGE expires every
    7 days (user-delegation cap when shared-key access is disabled), causing
    recurring 503 outages.

    This script uses the Linux Consumption identity-based deployment path:
        WEBSITE_RUN_FROM_PACKAGE = <blob-url-without-SAS>
        WEBSITE_RUN_FROM_PACKAGE_BLOB_MI_RESOURCE_ID = <UAMI resource id>
    The function host downloads the package itself using the UAMI (which has
    Storage Blob Data Reader/Contributor on the storage account). No SAS,
    no expiry, no recurring breakage.

    Pipeline per app:
        1. Build deployment zip via create_deploy_zip.py
        2. Upload to <container>/release.zip (Entra login, --auth-mode login)
        3. Ensure WEBSITE_RUN_FROM_PACKAGE + _MI_RESOURCE_ID settings
        4. Restart app

    Idempotent. Safe to re-run for every code change.

.NOTES
    First-time setup (already done; included here for reference):
      * Container deployment-chat / deployment-data exists in the storage acct
      * id-ai-demo-demo has Storage Blob Data Reader on the storage account
      * Storage account public network access is Enabled (Azure Policy may
        disable this periodically — run fix-storage-access.ps1 if so)
#>
param(
    [string]$ResourceGroup       = "rg-ai-demo-demo-centralus",
    [string]$StorageAccount      = "stai-demo6lkh37pzfa",
    [string]$ManagedIdentityName = "id-ai-demo-demo",
    [string]$ChatApp             = "func-ai-demo-chat-demo",
    [string]$DataApp             = "func-ai-demo-data-demo",
    [string]$ChatContainer       = "deployment-chat",
    [string]$DataContainer       = "deployment-data",
    [string]$ChatFunctionDir     = "$PSScriptRoot\..\functions\chat_api",
    [string]$DataFunctionDir     = "$PSScriptRoot\..\functions\data_tool_api",
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"

function Invoke-AzQuiet {
    # Run an az command tolerating its habit of writing progress to stderr.
    param([Parameter(ValueFromRemainingArguments)] [string[]]$Args)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & az @Args 2>&1 | Out-Null
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    if ($code -ne 0) { throw "az $($Args -join ' ') failed (exit $code)" }
}

Write-Host "=== Resolving managed identity ==="
$miResId = az identity show -g $ResourceGroup -n $ManagedIdentityName --query id -o tsv
if (-not $miResId) { throw "Could not resolve UAMI $ManagedIdentityName" }
Write-Host "  $miResId"

$jobs = @(
    [pscustomobject]@{ App=$DataApp; Dir=$DataFunctionDir; Container=$DataContainer; Zip="data_tool_api.zip" },
    [pscustomobject]@{ App=$ChatApp; Dir=$ChatFunctionDir; Container=$ChatContainer; Zip="chat_api.zip" }
)

foreach ($j in $jobs) {
    Write-Host "`n=== $($j.App) ==="
    $zipPath = Join-Path $env:TEMP $j.Zip

    if (-not $SkipBuild) {
        Write-Host "  [1/4] Building zip..."
        Push-Location $j.Dir
        try { python create_deploy_zip.py | Out-Host } finally { Pop-Location }
    } else {
        Write-Host "  [1/4] Skipping build (using existing $zipPath)"
    }
    if (-not (Test-Path $zipPath)) { throw "Zip not found at $zipPath" }
    $sizeMB = "{0:N1}" -f ((Get-Item $zipPath).Length / 1MB)

    Write-Host "  [2/4] Uploading $sizeMB MB -> $($j.Container)/release.zip"
    Invoke-AzQuiet storage blob upload `
        --account-name $StorageAccount `
        --container-name $j.Container `
        --name release.zip `
        --file $zipPath `
        --auth-mode login `
        --overwrite `
        --no-progress `
        --only-show-errors `
        --output none

    Write-Host "  [3/4] Ensuring WEBSITE_RUN_FROM_PACKAGE settings (MI auth)"
    $blobUrl = "https://$StorageAccount.blob.core.windows.net/$($j.Container)/release.zip"
    $tmp = [IO.Path]::GetTempFileName()
    @(
        @{ name="WEBSITE_RUN_FROM_PACKAGE";                     value=$blobUrl;  slotSetting=$false },
        @{ name="WEBSITE_RUN_FROM_PACKAGE_BLOB_MI_RESOURCE_ID"; value=$miResId;  slotSetting=$false }
    ) | ConvertTo-Json -Depth 5 | Set-Content -Path $tmp -Encoding utf8
    try {
        Invoke-AzQuiet functionapp config appsettings set `
            -g $ResourceGroup -n $j.App `
            --settings "@$tmp" `
            --output none
    } finally { Remove-Item $tmp -ErrorAction SilentlyContinue }

    Write-Host "  [4/4] Restarting $($j.App)"
    Invoke-AzQuiet functionapp restart -g $ResourceGroup -n $j.App
}

Write-Host "`nDone. Apps will cold-start in ~60-120s, then download the package via UAMI."
Write-Host "Probe:"
Write-Host "  GET  https://$DataApp.azurewebsites.net/api/openapi.json"
Write-Host "  POST https://$DataApp.azurewebsites.net/api/voucher-search  (body: {})"
Write-Host "  POST https://$ChatApp.azurewebsites.net/api/chat            (body: {`"message`":`"hi`"})"
