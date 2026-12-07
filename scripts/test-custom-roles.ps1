$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$pipeline = Get-Content -LiteralPath (Join-Path $repoRoot '.ado/deploy-infrastructure.yml') -Raw
$match = [regex]::Match($pipeline, '(?ms)displayName: Resolve custom role definitions.*?inlineScript: \|\r?\n(?<script>.*?)^          env:')
if (-not $match.Success) { throw 'Custom role resolution step was not found.' }
$resolveRoles = [scriptblock]::Create(($match.Groups['script'].Value -replace '(?m)^              ', ''))
$roleNames = [ordered]@{
    KEY_VAULT_ROLE_NAME = 'test-kv'
    STORAGE_BLOB_ROLE_NAME = 'test-blob'
    STORAGE_QUEUE_ROLE_NAME = 'test-queue'
    STORAGE_ACCOUNT_ROLE_NAME = 'test-account'
}
$parameterNames = @(
    'keyVaultRoleDefinitionId', 'storageBlobRoleDefinitionId',
    'storageQueueRoleDefinitionId', 'storageAccountRoleDefinitionId'
)
$previousEnvironment = @{}
$calls = New-Object 'System.Collections.Generic.List[object]'
$state = @{ mode = 'success' }
$expectedRoleId = '/subscriptions/test/providers/Microsoft.Authorization/roleDefinitions/00000000-0000-0000-0000-000000000001'

function az {
    $calls.Add(@($args))
    $global:LASTEXITCODE = 0
    switch ($state.mode) {
        'failed' { $global:LASTEXITCODE = 1; return }
        'missing' { return '[]' }
        'ambiguous' { return @(@{ id = $expectedRoleId }, @{ id = $expectedRoleId }) | ConvertTo-Json }
        'invalid' { return '[{"id":""}]' }
        default { return @(@{ id = $expectedRoleId }) | ConvertTo-Json -Depth 3 }
    }
}

try {
    foreach ($entry in $roleNames.GetEnumerator()) {
        $previousEnvironment[$entry.Key] = [Environment]::GetEnvironmentVariable($entry.Key, 'Process')
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
    }
    $messages = @(& $resolveRoles 6>&1 | ForEach-Object { "$_" })
    if ($calls.Count -ne 4) { throw 'All four configured roles must be resolved.' }
    $index = 0
    foreach ($entry in $roleNames.GetEnumerator()) {
        $call = $calls[$index]
        if (-not ($call -contains '--custom-role-only') -or -not ($call -contains $entry.Value)) {
            throw "Lookup must use the configured custom role '$($entry.Value)'."
        }
        $parameter = $parameterNames[$index]
        if ($messages -notcontains "##vso[task.setvariable variable=$parameter]$expectedRoleId") {
            throw "Resolved role must populate $parameter."
        }
        if (-not $pipeline.Contains("-$parameter `"`$($parameter)`"")) {
            throw "Deployment must pass the resolved $parameter to Bicep."
        }
        $index++
    }
    foreach ($mode in @('missing', 'ambiguous', 'invalid', 'failed', 'empty-name')) {
        $state.mode = $mode
        $calls.Clear()
        if ($mode -eq 'empty-name') { $env:KEY_VAULT_ROLE_NAME = '' }
        $failure = $null
        try { & $resolveRoles | Out-Null } catch { $failure = $_ }
        if (-not $failure) { throw "Role resolution must reject '$mode'." }
        $expectedCalls = 1
        if ($mode -eq 'empty-name') { $expectedCalls = 0 }
        if ($calls.Count -ne $expectedCalls) { throw "Role resolution did not stop on '$mode'." }
    }
    Write-Host 'PASS: custom role lookup, deployment overrides, and missing/ambiguous/invalid/failed role rejection.'
    $global:LASTEXITCODE = 0
} finally {
    foreach ($entry in $previousEnvironment.GetEnumerator()) {
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
    }
}
