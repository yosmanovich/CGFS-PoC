$ErrorActionPreference = 'Stop'
$cleanupScript = Join-Path $PSScriptRoot 'remove-environment.ps1'
$testRoot = Join-Path ([IO.Path]::GetTempPath()) "cgfs-cleanup-tests-$([guid]::NewGuid().ToString())"
New-Item -ItemType Directory -Path $testRoot | Out-Null
$configurationPath = Join-Path $testRoot 'variables.yml'
$configurationText = "variables:`n  - name: resourceGroupName`n    value: rg-cleanup-test`n"
$expectedSubscription = '00000000-0000-0000-0000-000000000001'
$parameters = @{
    ConfigurationPath = $configurationPath
    Confirm = $false
}
$groupId = "/subscriptions/$expectedSubscription/resourceGroups/rg-cleanup-test"
$calls = New-Object 'System.Collections.Generic.List[object]'
$state = @{ mode = 'success' }

function az {
    $arguments = @($args)
    $calls.Add($arguments)
    $global:LASTEXITCODE = 0
    $command = $arguments -join ' '
    if ($command -like 'account show *') {
        if ($state.mode -eq 'subscription-failed') { $global:LASTEXITCODE = 1; return }
        if ($state.mode -eq 'subscription-empty') { return }
        if ($state.mode -eq 'subscription-invalid') { return 'not-a-subscription-id' }
        return $expectedSubscription
    }
    if ($command -like 'group exists *') {
        if ($state.mode -eq 'already-deleted') { return 'false' }
        return 'true'
    }
    if ($command -like 'keyvault list-deleted *') {
        if ($state.mode -eq 'inventory-failed') { $global:LASTEXITCODE = 1; return }
        return @(
            @{ name = 'kv-deleted'; properties = @{ vaultId = "$groupId/providers/Microsoft.KeyVault/vaults/kv-deleted"; location = 'eastus' } },
            @{ name = 'kv-unrelated'; properties = @{ vaultId = "${groupId}-other/providers/Microsoft.KeyVault/vaults/kv-unrelated"; location = 'eastus' } }
        ) | ConvertTo-Json -Depth 4
    }
    if ($command -like 'keyvault list *') {
        return @(@{
            name = 'kv-active'
            location = 'eastus'
            properties = @{ enablePurgeProtection = ($state.mode -eq 'protected') }
        }) | ConvertTo-Json -Depth 4
    }
    if (($command -like 'group delete *' -and $state.mode -eq 'delete-failed') -or
        ($command -like 'keyvault purge *' -and $state.mode -eq 'purge-failed')) {
        $global:LASTEXITCODE = 1
        return
    }
}

function Assert-NoWrites {
    if (@($calls | Where-Object { ($_ -join ' ') -match '^(group delete|keyvault purge) ' }).Count -ne 0) {
        throw 'Preflight or WhatIf unexpectedly performed a destructive operation.'
    }
}

try {
Set-Content -LiteralPath $configurationPath -Value $configurationText
& $cleanupScript @parameters -WhatIf
Assert-NoWrites
$calls.Clear()
& $cleanupScript @parameters
$writes = @($calls | Where-Object { ($_ -join ' ') -match '^(group delete|keyvault purge) ' })
if ($writes.Count -ne 3 -or ($writes[0] -join ' ') -notlike 'group delete *') {
    throw 'Resource group deletion must precede the two matching vault purges.'
}
if ($writes[0] -contains '--no-wait') { throw 'Cleanup must wait for resource group deletion.' }
foreach ($call in $writes) {
    $index = [array]::IndexOf($call, '--subscription')
    if ($index -lt 0 -or $call[$index + 1] -ne $expectedSubscription) {
        throw 'Every destructive command must use the current Azure CLI subscription.'
    }
    if ($call -contains 'kv-unrelated') { throw 'Unrelated vault must never be purged.' }
}

if (-not ($writes[0] -contains 'rg-cleanup-test')) { throw 'Deletion must target the configured resource group.' }

foreach ($mode in @('protected', 'inventory-failed', 'delete-failed', 'purge-failed', 'subscription-failed', 'subscription-empty', 'subscription-invalid')) {
    $state.mode = $mode
    $calls.Clear()
    $failure = $null
    try { & $cleanupScript @parameters } catch { $failure = $_ }
    if (-not $failure) { throw "Cleanup must fail for '$mode'." }
    if ($mode -in @('protected', 'inventory-failed', 'subscription-failed', 'subscription-empty', 'subscription-invalid')) { Assert-NoWrites }
    if ($mode -eq 'delete-failed' -and
        @($calls | Where-Object { ($_ -join ' ') -like 'keyvault purge *' }).Count -ne 0) {
        throw 'Failed group deletion must prevent all purge attempts.'
    }
}

$state.mode = 'already-deleted'
$calls.Clear()
& $cleanupScript @parameters
$writes = @($calls | Where-Object { ($_ -join ' ') -match '^(group delete|keyvault purge) ' })
if ($writes.Count -ne 1 -or -not ($writes[0] -contains 'kv-deleted')) {
    throw 'Reruns must purge only matching deleted vaults when the group is already absent.'
}
foreach ($value in @('"rg-cleanup-test"', "'rg-cleanup-test'", 'rg-cleanup-test # target group')) {
    Set-Content -LiteralPath $configurationPath -Value ($configurationText.Replace('value: rg-cleanup-test', "value: $value"))
    $calls.Clear()
    & $cleanupScript @parameters -WhatIf
    Assert-NoWrites
    $groupLookup = @($calls | Where-Object { ($_ -join ' ') -like 'group exists *' })[0]
    if (-not ($groupLookup -contains 'rg-cleanup-test')) { throw 'Quoted configuration names and comments must resolve to the literal group name.' }
}
foreach ($configuration in @(
    "variables:`n  - name: differentVariable`n    value: rg-wrong`n",
    ($configurationText + $configurationText),
    ($configurationText.Replace('rg-cleanup-test', '$(resourceGroup)'))
)) {
    Set-Content -LiteralPath $configurationPath -Value $configuration
    $calls.Clear()
    $failure = $null
    try { & $cleanupScript @parameters -WhatIf } catch { $failure = $_ }
    if (-not $failure -or $calls.Count -ne 0) { throw 'Invalid configuration must fail before invoking Azure CLI.' }
}
Write-Host 'PASS: current subscription, configured group, cleanup preview, scoped purges, failure handling, and reruns (all Azure commands mocked).'
$global:LASTEXITCODE = 0
} finally {
    Remove-Item -LiteralPath $testRoot -Recurse -Force
}
