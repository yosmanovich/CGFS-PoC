#requires -Version 7.0
param(
    [Parameter(Mandatory)][string]$DeploymentOutputsPath,
    [ValidateRange(1, 60)][int]$Attempts = 20,
    [ValidateRange(0, 60)][int]$RetryDelaySeconds = 15
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'deployment-common.ps1')
$outputs = Read-DeploymentOutputs $DeploymentOutputsPath

function Invoke-SmokeRequest {
    param([string]$Uri, [string]$Method = 'GET', [hashtable]$Body)

    $request = @{ Uri = $Uri; Method = $Method; TimeoutSec = 120; UseBasicParsing = $true }
    if ($Body) {
        $request.ContentType = 'application/json'
        $request.Body = $Body | ConvertTo-Json -Depth 4
    }
    for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
        try {
            return Invoke-WebRequest @request
        } catch {
            $response = $_.Exception.Response
            $status = if ($response) { [int]$response.StatusCode } else { 0 }
            $transient = $status -in @(404, 408, 429, 500, 502, 503, 504) -or
                ($_.Exception -is [System.Net.WebException] -and
                    $_.Exception.Status -eq [System.Net.WebExceptionStatus]::Timeout)
            if (-not $transient -or $attempt -eq $Attempts) {
                throw
            }
            Write-Warning "Endpoint $Uri not ready (HTTP $status); retry $attempt/$Attempts."
            Start-Sleep -Seconds $RetryDelaySeconds
        }
    }
}

$null = Invoke-SmokeRequest -Uri $outputs.staticWebAppUrl
$null = Invoke-SmokeRequest -Uri "$($outputs.dataApiUrl)/api/openapi.json"
$samplePath = Join-Path (Split-Path -Parent $PSScriptRoot) 'functions/data_tool_api/sample_data/invoices.json'
$sample = @(Get-Content -LiteralPath $samplePath -Raw | ConvertFrom-Json -AsHashtable)[0]
$voucherId = $sample.voucherNumber
if (-not $voucherId) {
    throw 'The supplied sample data has no first voucherNumber to verify.'
}
$dataReady = $false
for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
    $voucher = (Invoke-SmokeRequest -Uri "$($outputs.dataApiUrl)/api/voucher-get" -Method POST -Body @{
        voucherId = $voucherId
    }).Content | ConvertFrom-Json -AsHashtable
    if ($voucher.count -eq 1 -and $voucher.results[0].voucherId -eq $voucherId -and
        $voucher.source -eq 'blob:data-files/invoices.json') {
        $dataReady = $true
        break
    }
    if ($attempt -lt $Attempts) {
        Write-Warning "Uploaded sample data is not yet available through the API; retry $attempt/$Attempts."
        Start-Sleep -Seconds $RetryDelaySeconds
    }
}
if (-not $dataReady) {
    throw 'Sample voucher verification failed or the API is silently falling back to bundled data instead of the uploaded blob.'
}

$conversationId = "pipeline-smoke-$([guid]::NewGuid().ToString())"
$operation = (Invoke-SmokeRequest -Uri "$($outputs.chatApiUrl)/api/chat" -Method POST -Body @{
    conversationId = $conversationId
    message = 'Hello! Please give a short greeting for this installation smoke test, without looking up data.'
}).Content | ConvertFrom-Json -AsHashtable
if (-not $operation.operationId -or $operation.conversationId -ne $conversationId) {
    throw 'Chat did not return the expected operation and conversation identifiers.'
}
$completed = $false
for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
    $status = (Invoke-SmokeRequest -Uri "$($outputs.chatApiUrl)/api/chat/operations/$($operation.operationId)").Content | ConvertFrom-Json -AsHashtable
    if ($status.status -eq 'failed') {
        throw 'Chat operation failed. Review application diagnostics in the customer environment.'
    }
    if ($status.status -eq 'completed') {
        if ([string]::IsNullOrWhiteSpace($status.reply) -or $status.reply -match 'Configure FOUNDRY settings') {
            throw 'Chat returned an empty or unconfigured-Foundry fallback response.'
        }
        $completed = $true
        break
    }
    if ($status.status -ne 'in_progress') {
        throw "Unexpected chat operation status: $($status.status)"
    }
    if ($attempt -lt $Attempts) { Start-Sleep -Seconds $RetryDelaySeconds }
}
if (-not $completed) {
    throw 'Chat operation did not complete within the configured polling budget.'
}
$thread = (Invoke-SmokeRequest -Uri "$($outputs.chatApiUrl)/api/chat/threads/$conversationId").Content | ConvertFrom-Json -AsHashtable
if ($thread.conversationId -ne $conversationId -or
    @($thread.messages | Where-Object { $_.role -eq 'assistant' }).Count -lt 1) {
    throw 'Conversation history did not retain the assistant response.'
}
$attachment = (Invoke-SmokeRequest -Uri "$($outputs.chatApiUrl)/api/chat/attachments" -Method POST -Body @{
    conversationId = $conversationId
    fileName = 'pipeline-smoke.txt'
    contentType = 'text/plain'
    base64Data = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('Deployment smoke test'))
}).Content | ConvertFrom-Json -AsHashtable
if ($attachment.storage -ne 'azure-blob') {
    throw 'Attachment upload did not confirm Azure Blob storage.'
}
Write-Host "Installation smoke tests passed for $($outputs.staticWebAppUrl)."
