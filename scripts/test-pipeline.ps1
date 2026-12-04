#requires -Version 7.0
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'deployment-common.ps1')
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Assert-Test {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) { throw $Message }
}

function Assert-TestThrows {
    param([scriptblock]$Action, [string]$Pattern)
    $failure = $null
    try { & $Action | Out-Null } catch { $failure = $_ }
    Assert-Test ($null -ne $failure) "Expected failure matching '$Pattern'."
    Assert-Test ($failure.Exception.Message -match $Pattern) "Unexpected failure: $($failure.Exception.Message)"
}

$testRoot = Join-Path ([IO.Path]::GetTempPath()) "cgfs-pipeline-tests-$([guid]::NewGuid().ToString())"
New-Item -ItemType Directory -Path $testRoot | Out-Null
$fixture = @{
    resourceGroupName = 'rg-ai-demo-test'
    storageAccountName = 'teststorage'
    chatFunctionAppName = 'test-chat'
    dataFunctionAppName = 'test-data'
    chatApiUrl = 'https://test-chat.azurewebsites.net'
    dataApiUrl = 'https://test-data.azurewebsites.net'
    staticWebAppName = 'test-web'
    staticWebAppUrl = 'https://actual-generated-host.azurestaticapps.net'
    managedIdentityPrincipalId = '00000000-0000-0000-0000-000000000001'
}
$calls = New-Object 'System.Collections.Generic.List[object]'
$azureState = @{ failGroup = $false; missingOutput = $false }

function az {
    $arguments = @($args)
    $calls.Add($arguments)
    $global:LASTEXITCODE = 0
    $command = $arguments -join ' '
    if ($command -like 'account show *') {
        return '{"name":"test-subscription","id":"00000000-0000-0000-0000-000000000002"}'
    }
    if ($command -like 'group create *' -and $azureState.failGroup) {
        $global:LASTEXITCODE = 7
        return
    }
    if ($command -like 'deployment group create *') {
        $raw = @{}
        foreach ($key in $fixture.Keys) { $raw[$key] = @{ value = $fixture[$key] } }
        if ($azureState.missingOutput) { $raw.Remove('chatApiUrl') }
        return $raw | ConvertTo-Json -Depth 3
    }
    if ($command -like 'staticwebapp secrets list *') {
        return 'pipeline-test-token'
    }
}

$frontendState = @{ failBuild = $false; token = ''; arguments = @() }
function npm {
    $global:LASTEXITCODE = 0
    if ($frontendState.failBuild -and $args[0] -eq 'run') { $global:LASTEXITCODE = 9 }
}
function npx {
    $global:LASTEXITCODE = 0
    $frontendState.arguments = @($args)
    $frontendState.token = $env:SWA_CLI_DEPLOYMENT_TOKEN
}

$pythonState = @{ fail = $false }
function python {
    $arguments = @($args)
    $global:LASTEXITCODE = 0
    if ($pythonState.fail) {
        $global:LASTEXITCODE = 8
        return
    }
    $target = $arguments[[array]::IndexOf($arguments, '--target') + 1]
    New-Item -ItemType Directory -Path $target -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $target 'test_dependency.py') -Value '# dependency fixture'
}

$smokeState = @{
    source = 'blob:data-files/invoices.json'
    reply = 'Hello from the model.'
    status = 'completed'
    conversationId = ''
}
function Invoke-WebRequest {
    param($Uri, $Method, $TimeoutSec, [switch]$UseBasicParsing, $ContentType, $Body)
    $content = @{}
    if ($Uri -like '*/api/voucher-get') {
        $id = ($Body | ConvertFrom-Json).voucherId
        $content = @{
            count = 1
            results = @(@{ voucherId = $id; raw = '{"BBFY":2026,"bbfy":2026}' | ConvertFrom-Json -AsHashtable })
            source = $smokeState.source
        }
    } elseif ($Uri -like '*/api/chat') {
        $smokeState.conversationId = ($Body | ConvertFrom-Json).conversationId
        $content = @{ conversationId = $smokeState.conversationId; operationId = 'test-operation' }
    } elseif ($Uri -like '*/api/chat/operations/*') {
        $content = @{ status = $smokeState.status; reply = $smokeState.reply }
    } elseif ($Uri -like '*/api/chat/threads/*') {
        $content = @{ conversationId = $smokeState.conversationId; messages = @(@{ role = 'assistant' }) }
    } elseif ($Uri -like '*/api/chat/attachments') {
        $content = @{ storage = 'azure-blob' }
    }
    return [pscustomobject]@{ Content = ($content | ConvertTo-Json -Depth 4) }
}

try {
    $azureState.failGroup = $true
    Assert-TestThrows {
        Invoke-CheckedCommand az @('group', 'create', '--name', 'test')
    } 'az failed \(exit 7\)'
    Assert-TestThrows {
        Invoke-CheckedCommand cgfs-command-that-does-not-exist
    } 'not recognized'
    $azureState.failGroup = $false
    Write-Host 'PASS: failed or missing native commands cannot report success.'

    $outputsPath = Join-Path $testRoot 'deployment.json'
    $parameters = @{
        Stage = 'Infrastructure'
        Location = 'eastus2'
        EnvironmentName = 'test'
        FoundryProjectEndpoint = 'https://test.services.ai.azure.com/api/projects/test'
        FoundryResourceId = '/subscriptions/test/resourceGroups/test/providers/Microsoft.CognitiveServices/accounts/test'
        FoundryAgentName = 'test-agent'
        DeploymentOutputsPath = $outputsPath
    }
    $invalidParameters = $parameters.Clone()
    $invalidParameters.FoundryProjectEndpoint = 'configure-for-deployment'
    $calls.Clear()
    Assert-TestThrows { & (Join-Path $PSScriptRoot 'deploy.ps1') @invalidParameters } 'HTTPS Foundry project URL'
    Assert-Test ($calls.Count -eq 0) 'Invalid configuration must fail before any Azure operation.'
    & (Join-Path $PSScriptRoot 'deploy.ps1') @parameters
    $outputs = Read-DeploymentOutputs $outputsPath
    Assert-Test ($outputs.chatApiUrl -eq $fixture.chatApiUrl) 'Infrastructure output parsing lost the actual endpoint.'
    $grant = @($calls | Where-Object { ($_ -join ' ') -like 'role assignment create *' })[0]
    Assert-Test ($grant -contains '--assignee-object-id') 'Role grant must use the identity object ID without a Graph lookup.'
    $corsCalls = @($calls | Where-Object { ($_ -join ' ') -like 'functionapp cors add *' })
    Assert-Test ($corsCalls.Count -eq 2) 'Both Function Apps require CORS configuration.'
    foreach ($call in $corsCalls) {
        Assert-Test ($call -contains $fixture.staticWebAppUrl) 'CORS must use the actual generated Static Web App origin.'
    }
    Assert-Test (@($calls | Where-Object { ($_ -join ' ') -match 'signed-in-user|WEBSITE_RUN_FROM_PACKAGE' }).Count -eq 0) 'Pipeline must not use interactive users or unsupported Flex package settings.'
    Write-Host 'PASS: infrastructure uses actual outputs, service-principal grants, and actual CORS origins.'

    $azureState.failGroup = $true
    $calls.Clear()
    Assert-TestThrows { & (Join-Path $PSScriptRoot 'deploy.ps1') @parameters } 'az failed \(exit 7\)'
    Assert-Test (@($calls | Where-Object { ($_ -join ' ') -like 'deployment group *' }).Count -eq 0) 'Infrastructure must stop when resource-group creation fails.'
    $azureState.failGroup = $false
    $azureState.missingOutput = $true
    Assert-TestThrows { & (Join-Path $PSScriptRoot 'deploy.ps1') @parameters } "required output 'chatApiUrl'"
    $azureState.missingOutput = $false
    Write-Host 'PASS: infrastructure failures and incomplete outputs stop downstream deployment.'

    $packagePath = Join-Path $testRoot 'packages'
    & (Join-Path $PSScriptRoot 'build-functions.ps1') -OutputDirectory $packagePath
    foreach ($app in @('chat_api', 'data_tool_api')) {
        $zip = [IO.Compression.ZipFile]::OpenRead((Join-Path $packagePath "$app.zip"))
        try {
            $names = @($zip.Entries | ForEach-Object { $_.FullName.Replace('\', '/') })
            Assert-Test ($names -contains 'function_app.py') 'Function entry point must be at the archive root.'
            Assert-Test ($names -contains '.python_packages/lib/site-packages/test_dependency.py') 'Archive must retain hidden Python dependency directory.'
            Assert-Test (-not ($names -contains 'local.settings.json')) 'Local credentials must not be packaged.'
            if ($app -eq 'data_tool_api') {
                Assert-Test ($names -contains 'sample_data/invoices.json') 'Data package must include the supported bundled sample asset.'
            }
        } finally { $zip.Dispose() }
    }
    $pythonState.fail = $true
    Assert-TestThrows {
        & (Join-Path $PSScriptRoot 'build-functions.ps1') -OutputDirectory (Join-Path $testRoot 'failed-packages')
    } 'python failed \(exit 8\)'
    Assert-Test (-not (Test-Path (Join-Path $testRoot 'failed-packages/chat_api.zip'))) 'A failed dependency build must not publish a package.'
    Write-Host 'PASS: packages include runtime dependencies and sample data; failed builds do not create artifacts.'

    $installerRoot = Join-Path $testRoot 'installer'
    $installerScripts = Join-Path $installerRoot 'scripts'
    $installerFrontend = Join-Path $installerRoot 'frontend'
    New-Item -ItemType Directory -Path $installerScripts, (Join-Path $installerFrontend 'dist') -Force | Out-Null
    foreach ($name in @('deploy.ps1', 'deployment-common.ps1')) {
        Copy-Item (Join-Path $PSScriptRoot $name) $installerScripts
    }
    Set-Content (Join-Path $installerFrontend 'staticwebapp.config.json') '{}'
    $oldToken = $env:SWA_CLI_DEPLOYMENT_TOKEN
    try {
        $env:SWA_CLI_DEPLOYMENT_TOKEN = 'previous-test-token'
        & (Join-Path $installerScripts 'deploy.ps1') -Stage Frontend -DeploymentOutputsPath $outputsPath
        Assert-Test ($frontendState.token -eq 'pipeline-test-token') 'Frontend publish must use the runtime deployment token.'
        Assert-Test (-not ($frontendState.arguments -contains 'pipeline-test-token')) 'Deployment token must not be a command-line argument.'
        Assert-Test ($env:SWA_CLI_DEPLOYMENT_TOKEN -eq 'previous-test-token') 'Publishing must restore the prior environment token.'
        $frontendState.failBuild = $true
        Assert-TestThrows {
            & (Join-Path $installerScripts 'deploy.ps1') -Stage Frontend -DeploymentOutputsPath $outputsPath
        } 'npm failed \(exit 9\)'
        Assert-Test ($env:SWA_CLI_DEPLOYMENT_TOKEN -eq 'previous-test-token') 'Failed publishing must also restore the token.'
    } finally { $env:SWA_CLI_DEPLOYMENT_TOKEN = $oldToken }
    Write-Host 'PASS: frontend build failures stop publishing and runtime tokens are not passed on the command line.'

    $smokeParameters = @{ DeploymentOutputsPath = $outputsPath; Attempts = 1; RetryDelaySeconds = 0 }
    & (Join-Path $PSScriptRoot 'test-deployment.ps1') @smokeParameters
    $smokeState.source = 'local/sample_data/invoices.json'
    Assert-TestThrows { & (Join-Path $PSScriptRoot 'test-deployment.ps1') @smokeParameters } 'falling back to bundled data'
    $smokeState.source = 'blob:data-files/invoices.json'
    $smokeState.reply = 'Configure FOUNDRY settings to enable model-based responses.'
    Assert-TestThrows { & (Join-Path $PSScriptRoot 'test-deployment.ps1') @smokeParameters } 'fallback response'
    $smokeState.reply = 'Hello'
    $smokeState.status = 'failed'
    Assert-TestThrows { & (Join-Path $PSScriptRoot 'test-deployment.ps1') @smokeParameters } 'Chat operation failed'
    $smokeState.status = 'in_progress'
    Assert-TestThrows { & (Join-Path $PSScriptRoot 'test-deployment.ps1') @smokeParameters } 'did not complete'
    Write-Host 'PASS: smoke checks reject local-data/model fallbacks, failed operations, and polling timeouts.'
    Write-Host 'All pipeline regression checks passed (Azure, package installation, and HTTP calls were mocked).'
    # Expected failure cases must not leak a nonzero native exit code to the ADO task.
    $global:LASTEXITCODE = 0
} finally {
    Remove-Item -LiteralPath $testRoot -Recurse -Force
}
