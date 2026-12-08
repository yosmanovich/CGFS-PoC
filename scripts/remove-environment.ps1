<#
.SYNOPSIS
    Deletes a resource group and permanently purges its Key Vaults.
.DESCRIPTION
    Requires Azure CLI authentication, resource group deletion permission, and
    Key Vault purge permission. Supports WhatIf and prompts before destructive
    operations. Already soft-deleted vaults are matched by their original ARM ID.
    Uses the current Azure CLI subscription and the configured resourceGroupName.
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [ValidateNotNullOrEmpty()]
    [string]$ConfigurationPath = (Join-Path $PSScriptRoot '..\.ado\Environment\demo-variables.yml')
)

$ErrorActionPreference = 'Stop'
$configuration = Get-Content -LiteralPath $ConfigurationPath -Raw
# Accept only the repository's name/value entry with a literal resource group name.
$entries = [regex]::Matches($configuration, '(?m)^[ \t]*-[ \t]+name:[ \t]*resourceGroupName[ \t]*\r?\n[ \t]+value:[ \t]*(?<value>[^\r\n]+)')
if ($entries.Count -ne 1) { throw 'Configuration must contain exactly one resourceGroupName name/value entry.' }
$scalar = [regex]::Match($entries[0].Groups['value'].Value.Trim(), '^(?:"(?<name>[A-Za-z0-9_.()-]{1,90})"|''(?<name>[A-Za-z0-9_.()-]{1,90})''|(?<name>[A-Za-z0-9_.()-]{1,90}))(?:[ \t]+#.*)?$')
if (-not $scalar.Success -or $scalar.Groups['name'].Value.EndsWith('.')) {
    throw 'resourceGroupName must be a literal resource group name, optionally quoted, in the configuration file.'
}
$ResourceGroup = $scalar.Groups['name'].Value
$subscription = az account show --query id --output tsv
if ($LASTEXITCODE -ne 0) { throw 'Failed to read the current Azure CLI subscription. Run az login and az account set first.' }
$subscriptionGuid = [guid]::Empty
if (-not [guid]::TryParse([string]$subscription, [ref]$subscriptionGuid) -or $subscriptionGuid -eq [guid]::Empty) {
    throw 'Azure CLI did not return a valid current subscription ID.'
}
$SubscriptionId = $subscriptionGuid.ToString()
Write-Host "Cleanup target: subscription '$SubscriptionId', resource group '$ResourceGroup' (configuration: $ConfigurationPath)."
$resourceGroupId = "/subscriptions/$SubscriptionId/resourceGroups/$ResourceGroup"
$vaultPrefix = "$resourceGroupId/providers/Microsoft.KeyVault/vaults/"
$vaults = @{}

$groupExists = az group exists --subscription "$SubscriptionId" --name $ResourceGroup --output tsv
if ($LASTEXITCODE -ne 0) { throw 'Failed to check whether the resource group exists.' }
if ($groupExists -notin @('true', 'false')) { throw 'Azure CLI did not return a valid resource group existence result.' }

if ($groupExists -eq 'true') {
    $vaultJson = az keyvault list --subscription "$SubscriptionId" --resource-group $ResourceGroup --output json
    if ($LASTEXITCODE -ne 0) { throw 'Failed to inventory Key Vaults. No resources were deleted.' }
    foreach ($vault in ($vaultJson -join [Environment]::NewLine | ConvertFrom-Json)) {
        if ($vault.properties.enablePurgeProtection) {
            throw "Vault '$($vault.name)' has purge protection enabled. It cannot be purged until its retention period expires; no resources were deleted."
        }
        $vaults[$vault.name] = $vault.location
    }
}

$deletedJson = az keyvault list-deleted --subscription "$SubscriptionId" --output json
if ($LASTEXITCODE -ne 0) { throw 'Failed to inventory deleted Key Vaults. No resources were deleted.' }
foreach ($vault in ($deletedJson -join [Environment]::NewLine | ConvertFrom-Json)) {
    if ($vault.properties.vaultId -and $vault.properties.vaultId.StartsWith($vaultPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        $vaults[$vault.name] = $vault.properties.location
    }
}
foreach ($name in $vaults.Keys) {
    if ([string]::IsNullOrWhiteSpace($name) -or [string]::IsNullOrWhiteSpace($vaults[$name])) {
        throw 'Key Vault inventory returned an empty name or location. No resources were deleted.'
    }
}

if ($groupExists -eq 'false' -and $vaults.Count -eq 0) {
    Write-Host "Resource group '$ResourceGroup' is absent and no matching deleted Key Vaults were found."
    return
}

$action = "Delete all resources in the group and permanently purge these Key Vaults: $($vaults.Keys -join ', ')"
if (-not $PSCmdlet.ShouldProcess($resourceGroupId, $action)) { return }

if ($groupExists -eq 'true') {
    az group delete --subscription "$SubscriptionId" --name $ResourceGroup --yes --output none
    if ($LASTEXITCODE -ne 0) { throw 'Resource group deletion failed. No Key Vault purge was attempted.' }
}
foreach ($name in $vaults.Keys) {
    az keyvault purge --subscription "$SubscriptionId" --name $name --location $vaults[$name] --output none
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to purge Key Vault '$name'. The resource group may already be deleted. Check purge permissions and purge protection, then rerun the script."
    }
}
Write-Host "Cleanup completed for '$ResourceGroup'; purge requests succeeded for $($vaults.Count) Key Vault(s)."
