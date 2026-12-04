<#
.SYNOPSIS
    One-shot migration from SAS-based WEBSITE_RUN_FROM_PACKAGE to
    Flex Consumption native managed-identity deployment.

.DESCRIPTION
    1. Ensures the 'deploymentpackage' container exists.
    2. Restores functionAppConfig.deployment.storage on both Function Apps
       (blobContainer + UserAssignedIdentity auth).
    3. Removes the WEBSITE_RUN_FROM_PACKAGE app setting.
    4. Publishes both apps via 'func azure functionapp publish' — the Core
       Tools detect Flex Consumption and upload the zip to the configured
       blob container, authenticating with the function app's managed identity.
       No SAS, no expiry, no recurring breakage.

    Run once. After this you redeploy with 'func azure functionapp publish'
    from the function folders — same as scripts/deploy.ps1 step 6/7.
#>
param(
    [string]$ResourceGroup = "rg-ai-demo-demo-centralus",
    [string]$StorageAccount = "stai-demo6lkh37pzfa",
    [string]$ManagedIdentityName = "id-ai-demo-demo",
    [string]$ChatApp = "func-ai-demo-chat-demo",
    [string]$DataApp = "func-ai-demo-data-demo",
    [string]$ChatFunctionDir = "$PSScriptRoot\..\functions\chat_api",
    [string]$DataFunctionDir = "$PSScriptRoot\..\functions\data_tool_api"
)

$ErrorActionPreference = "Stop"

Write-Host "[1/6] Ensuring storage public network access..." -ForegroundColor Cyan
az storage account update -n $StorageAccount -g $ResourceGroup --public-network-access Enabled -o none

Write-Host "[2/6] Ensuring per-app deployment containers exist..." -ForegroundColor Cyan
$chatContainer = 'deployment-chat'
$dataContainer = 'deployment-data'
az storage container create --name $chatContainer --account-name $StorageAccount --auth-mode login -o none
az storage container create --name $dataContainer --account-name $StorageAccount --auth-mode login -o none
Write-Host "  OK ($chatContainer, $dataContainer)"

Write-Host "[3/6] Resolving managed identity resource ID..." -ForegroundColor Cyan
$miId = az identity show -n $ManagedIdentityName -g $ResourceGroup --query id -o tsv
if (-not $miId) { throw "Managed identity '$ManagedIdentityName' not found in $ResourceGroup." }
$chatBlobBase = "https://$StorageAccount.blob.core.windows.net/$chatContainer"
$dataBlobBase = "https://$StorageAccount.blob.core.windows.net/$dataContainer"
Write-Host "  MI: $miId"

function Restore-FlexDeploymentStorage {
    param([string]$AppName, [string]$BlobBase)

    Write-Host "  -> $AppName ($BlobBase)" -ForegroundColor DarkGray
    $siteId = az functionapp show -g $ResourceGroup -n $AppName --query id -o tsv

    # PATCH the FULL functionAppConfig — the live config was wiped to null, so
    # a partial body would also wipe runtime/scale. Mirrors infra/main.bicep.
    $body = @{
        properties = @{
            functionAppConfig = @{
                deployment = @{
                    storage = @{
                        type  = 'blobContainer'
                        value = $BlobBase
                        authentication = @{
                            type = 'UserAssignedIdentity'
                            userAssignedIdentityResourceId = $miId
                        }
                    }
                }
                scaleAndConcurrency = @{
                    maximumInstanceCount = 40
                    instanceMemoryMB     = 2048
                    alwaysReady = @(
                        @{ name = 'http'; instanceCount = 1 }
                    )
                }
                runtime = @{
                    name    = 'python'
                    version = '3.11'
                }
            }
        }
    } | ConvertTo-Json -Depth 10 -Compress

    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("flex-deploy-" + $AppName + ".json")
    Set-Content -Path $tmp -Value $body -Encoding utf8
    try {
        az rest --method PATCH --uri "https://management.azure.com$siteId`?api-version=2024-04-01" --body "@$tmp" -o none
    } finally {
        Remove-Item $tmp -ErrorAction SilentlyContinue
    }

    # Remove the obsolete SAS setting if present (Flex doesn't use it).
    az functionapp config appsettings delete -g $ResourceGroup -n $AppName `
        --setting-names WEBSITE_RUN_FROM_PACKAGE -o none 2>$null
}

Write-Host "[4/6] Restoring Flex deployment.storage config (MI-based)..." -ForegroundColor Cyan
Restore-FlexDeploymentStorage -AppName $ChatApp -BlobBase $chatBlobBase
Restore-FlexDeploymentStorage -AppName $DataApp -BlobBase $dataBlobBase

Write-Host "[5/6] Building zips and uploading to deployment containers (Entra login)..." -ForegroundColor Cyan

function Build-And-UploadZip {
    param([string]$Dir, [string]$AppName, [string]$Container, [string]$BlobName)

    Write-Host "  -> $AppName" -ForegroundColor DarkGray
    $builder = Join-Path $Dir 'create_deploy_zip.py'
    if (-not (Test-Path $builder)) { throw "create_deploy_zip.py not found in $Dir" }
    Write-Host "     Building zip..."
    & python $builder | Out-Host
    $expectedName = if ($AppName -like '*chat*') { 'chat_api.zip' } else { 'data_tool_api.zip' }
    $zipPath = Join-Path $env:TEMP $expectedName
    if (-not (Test-Path $zipPath)) { throw "Expected zip not found at $zipPath" }
    $sizeMB = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
    Write-Host "     Uploading $zipPath ($sizeMB MB) -> $Container/$BlobName ..."
    # az writes its progress bar to stderr; temporarily relax $ErrorActionPreference
    # so PowerShell doesn't treat stderr text as a terminating error.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        az storage blob upload `
            --account-name $StorageAccount `
            --container-name $Container `
            --name $BlobName `
            --file $zipPath `
            --auth-mode login `
            --overwrite `
            --no-progress `
            --only-show-errors `
            --output none 2>&1 | Out-Null
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    if ($code -ne 0) { throw "Blob upload failed for $AppName (exit $code)" }
    Write-Host "     Done."
}

Build-And-UploadZip -Dir (Resolve-Path $DataFunctionDir) -AppName $DataApp -Container $dataContainer -BlobName 'release.zip'
Build-And-UploadZip -Dir (Resolve-Path $ChatFunctionDir) -AppName $ChatApp -Container $chatContainer -BlobName 'release.zip'

Write-Host "[6/6] Restarting function apps..." -ForegroundColor Cyan
az functionapp restart -g $ResourceGroup -n $ChatApp -o none
az functionapp restart -g $ResourceGroup -n $DataApp -o none

Write-Host ""
Write-Host "Done. Both apps now mount the deployment package via managed identity." -ForegroundColor Green
Write-Host "Going forward, redeploy with:" -ForegroundColor Green
Write-Host "  python functions\chat_api\create_deploy_zip.py" -ForegroundColor Gray
Write-Host "  az storage blob upload -c $chatContainer --account-name $StorageAccount --auth-mode login --name release.zip --file `$env:TEMP\chat_api.zip --overwrite" -ForegroundColor Gray
Write-Host "  az functionapp restart -g $ResourceGroup -n $ChatApp" -ForegroundColor Gray
Write-Host "(same pattern for data app)" -ForegroundColor Gray
