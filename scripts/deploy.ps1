<#
.SYNOPSIS
    Deploys the demo interactively authenticated via Azure CLI or from an ADO service connection.
.DESCRIPTION
    All deploys infrastructure, packages both Functions, and publishes the frontend.
    Infrastructure and Frontend are independently callable by the ADO pipeline;
    AzureFunctionApp@2 deploys the pipeline's prebuilt Flex Consumption packages.
#>
param(
    [ValidateSet('All', 'Infrastructure', 'Frontend')]
    [string]$Stage = 'All',
    [string]$Location = 'eastus2',
    [ValidatePattern('^[a-z0-9]{2,10}$')]
    [string]$EnvironmentName = 'demo',
    [string]$FoundryProjectEndpoint = '',
    [string]$FoundryClassificationModel = 'gpt-5-mini',
    [string]$FoundryResourceId = '',
    [string]$FoundryAgentName = '',
    [string]$StaticWebAppLocation = 'eastus2',
    [string]$DeploymentOutputsPath = ''
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'deployment-common.ps1')
$repoRoot = Split-Path -Parent $PSScriptRoot

if ($Stage -ne 'Frontend') {
    if ($FoundryProjectEndpoint -notmatch '^https://[a-zA-Z0-9.-]+/api/projects/[^/?#\s]+/?$') {
        throw 'FoundryProjectEndpoint must be an HTTPS Foundry project URL ending in /api/projects/<project>.'
    }
    if ([string]::IsNullOrWhiteSpace($FoundryClassificationModel)) {
        throw 'FoundryClassificationModel must name an existing model deployment.'
    }
    if ($Stage -eq 'Infrastructure' -and (
        [string]::IsNullOrWhiteSpace($FoundryAgentName) -or $FoundryAgentName -eq 'configure-for-deployment'
    )) {
        throw 'The pipeline requires the name of the existing Foundry agent.'
    }
    if ($Stage -eq 'Infrastructure' -and -not $FoundryResourceId) {
        throw 'The pipeline requires FoundryResourceId to configure access without a manual installation step.'
    }
    if ($FoundryResourceId -and $FoundryResourceId -notmatch '^/subscriptions/[^/]+/resourceGroups/[^/]+/providers/Microsoft\.CognitiveServices/accounts/[^/\s]+$') {
        throw 'FoundryResourceId must identify an existing Microsoft.CognitiveServices/accounts resource.'
    }
    if (-not $DeploymentOutputsPath) {
        $DeploymentOutputsPath = Join-Path ([IO.Path]::GetTempPath()) "cgfs-deployment-$EnvironmentName.json"
    }

    $account = (Invoke-CheckedCommand az @(
        'account', 'show', '--query', '{name:name,id:id}', '--output', 'json', '--only-show-errors'
    ) -Capture) -join [Environment]::NewLine | ConvertFrom-Json
    if (-not $account.id) {
        throw 'No Azure subscription is selected. Authenticate through the ADO service connection or az login.'
    }
    Write-Host "Deploying environment '$EnvironmentName' to subscription '$($account.name)' ($($account.id))."
    if ($FoundryResourceId) {
        Invoke-CheckedCommand az @('resource', 'show', '--ids', $FoundryResourceId, '--query', 'id', '--output', 'tsv', '--only-show-errors')
    }
    Invoke-CheckedCommand az @('bicep', 'version')
    $resourceGroup = "rg-ai-demo-$EnvironmentName"
    Invoke-CheckedCommand az @('group', 'create', '--name', $resourceGroup, '--location', $Location, '--output', 'none', '--only-show-errors')
    $deploymentArguments = @(
        '--resource-group', $resourceGroup,
        '--template-file', (Join-Path $repoRoot 'infra/main.bicep'),
        '--parameters', (Join-Path $repoRoot 'infra/main.bicepparam'),
        '--parameters', "environmentName=$EnvironmentName", "location=$Location",
        "staticWebAppLocation=$StaticWebAppLocation",
        "foundryProjectEndpoint=$FoundryProjectEndpoint",
        "foundryClassificationModel=$FoundryClassificationModel",
        '--only-show-errors'
    )
    if ($FoundryAgentName) {
        $deploymentArguments += @('--parameters', "foundryAgentName=$FoundryAgentName")
    }
    Invoke-CheckedCommand az (@('deployment', 'group', 'validate') + $deploymentArguments + @('--output', 'none'))
    $rawOutputs = (Invoke-CheckedCommand az (
        @('deployment', 'group', 'create', '--name', "install-$EnvironmentName") +
        $deploymentArguments + @('--query', 'properties.outputs', '--output', 'json')
    ) -Capture) -join [Environment]::NewLine | ConvertFrom-Json

    $outputs = [ordered]@{}
    foreach ($name in @(
        'resourceGroupName', 'storageAccountName', 'chatFunctionAppName',
        'dataFunctionAppName', 'chatApiUrl', 'dataApiUrl',
        'staticWebAppName', 'staticWebAppUrl', 'managedIdentityPrincipalId'
    )) {
        $property = $rawOutputs.PSObject.Properties[$name]
        if (-not $property -or [string]::IsNullOrWhiteSpace([string]$property.Value.value)) {
            throw "Infrastructure deployment did not return required output '$name'."
        }
        $outputs[$name] = [string]$property.Value.value
    }
    $fullOutputsPath = [IO.Path]::GetFullPath($DeploymentOutputsPath)
    New-Item -ItemType Directory -Path (Split-Path -Parent $fullOutputsPath) -Force | Out-Null
    $outputs | ConvertTo-Json | Set-Content -LiteralPath $fullOutputsPath -Encoding utf8
    $outputs = Read-DeploymentOutputs $fullOutputsPath

    if ($FoundryResourceId) {
        Invoke-CheckedCommand az @(
            'role', 'assignment', 'create',
            '--assignee-object-id', $outputs.managedIdentityPrincipalId,
            '--assignee-principal-type', 'ServicePrincipal',
            '--role', 'Cognitive Services User', '--scope', $FoundryResourceId,
            '--output', 'none', '--only-show-errors'
        )
    } else {
        Write-Warning "Foundry access was not configured. Grant Cognitive Services User to $($outputs.managedIdentityPrincipalId) before using chat."
    }
    Invoke-CheckedCommand az @(
        'storage', 'blob', 'upload', '--account-name', $outputs.storageAccountName,
        '--container-name', 'data-files', '--name', 'invoices.json',
        '--file', (Join-Path $repoRoot 'functions/data_tool_api/sample_data/invoices.json'),
        '--auth-mode', 'login', '--overwrite', '--output', 'none', '--only-show-errors'
    )
    foreach ($appName in @($outputs.chatFunctionAppName, $outputs.dataFunctionAppName)) {
        Invoke-CheckedCommand az @(
            'functionapp', 'cors', 'add', '--name', $appName,
            '--resource-group', $outputs.resourceGroupName,
            '--allowed-origins', $outputs.staticWebAppUrl, '--output', 'none', '--only-show-errors'
        )
    }
    Write-Host "Infrastructure and configuration complete. Outputs: $fullOutputsPath"
    if ($Stage -eq 'Infrastructure') {
        return
    }
} else {
    if (-not $DeploymentOutputsPath) {
        throw 'Frontend requires DeploymentOutputsPath from a successful Infrastructure stage.'
    }
    $outputs = Read-DeploymentOutputs $DeploymentOutputsPath
}

if ($Stage -eq 'All') {
    $packageDirectory = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
    try {
        & (Join-Path $PSScriptRoot 'build-functions.ps1') -OutputDirectory $packageDirectory
        foreach ($app in @(
            @{ name = $outputs.dataFunctionAppName; package = 'data_tool_api.zip' },
            @{ name = $outputs.chatFunctionAppName; package = 'chat_api.zip' }
        )) {
            Invoke-CheckedCommand az @(
                'functionapp', 'deployment', 'source', 'config-zip',
                '--resource-group', $outputs.resourceGroupName, '--name', $app.name,
                '--src', (Join-Path $packageDirectory $app.package),
                '--build-remote', 'false', '--output', 'none', '--only-show-errors'
            )
        }
    } finally {
        if (Test-Path -LiteralPath $packageDirectory) {
            Remove-Item -LiteralPath $packageDirectory -Recurse -Force
        }
    }
}

$frontend = Join-Path $repoRoot 'frontend'
$oldChatUrl = $env:VITE_CHAT_API_URL
$oldAttachmentsUrl = $env:VITE_CHAT_ATTACHMENTS_URL
$oldToken = $env:SWA_CLI_DEPLOYMENT_TOKEN
try {
    $env:VITE_CHAT_API_URL = "$($outputs.chatApiUrl)/api/chat"
    $env:VITE_CHAT_ATTACHMENTS_URL = "$($outputs.chatApiUrl)/api/chat/attachments"
    Invoke-CheckedCommand npm @('ci', '--prefix', $frontend)
    Invoke-CheckedCommand npm @('run', 'build', '--prefix', $frontend)
    Copy-Item -LiteralPath (Join-Path $frontend 'staticwebapp.config.json') -Destination (Join-Path $frontend 'dist')
    $token = ((Invoke-CheckedCommand az @(
        'staticwebapp', 'secrets', 'list', '--name', $outputs.staticWebAppName,
        '--resource-group', $outputs.resourceGroupName,
        '--query', 'properties.apiKey', '--output', 'tsv', '--only-show-errors'
    ) -Capture) -join '').Trim()
    if (-not $token) {
        throw 'Static Web App deployment token was not returned.'
    }
    if ($env:TF_BUILD -eq 'True') {
        Write-Host "##vso[task.setsecret]$token"
    }
    $env:SWA_CLI_DEPLOYMENT_TOKEN = $token
    Invoke-CheckedCommand npx @(
        '--yes', '@azure/static-web-apps-cli@2.0.7', 'deploy',
        (Join-Path $frontend 'dist'), '--env', 'production'
    )
} finally {
    $env:SWA_CLI_DEPLOYMENT_TOKEN = $oldToken
    $env:VITE_CHAT_API_URL = $oldChatUrl
    $env:VITE_CHAT_ATTACHMENTS_URL = $oldAttachmentsUrl
    $token = $null
}
Write-Host "Application published: $($outputs.staticWebAppUrl). Run scripts/test-deployment.ps1 to verify it."
