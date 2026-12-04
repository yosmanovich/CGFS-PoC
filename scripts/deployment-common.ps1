function Invoke-CheckedCommand {
    param(
        [Parameter(Mandatory, Position = 0)][string]$Command,
        [Parameter(Position = 1)][string[]]$Arguments = @(),
        [switch]$Capture
    )

    Get-Command -Name $Command -ErrorAction Stop | Out-Null
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $global:LASTEXITCODE = 0
        $output = & $Command @Arguments
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($exitCode -ne 0) {
        throw "$Command failed (exit $exitCode). Review the preceding tool diagnostics."
    }
    if ($Capture) {
        return $output
    }
    $output | Out-Host
}

function Read-DeploymentOutputs {
    param([Parameter(Mandatory)][string]$Path)

    $outputs = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    foreach ($name in @(
        'resourceGroupName', 'storageAccountName', 'chatFunctionAppName',
        'dataFunctionAppName', 'chatApiUrl', 'dataApiUrl',
        'staticWebAppName', 'staticWebAppUrl', 'managedIdentityPrincipalId'
    )) {
        $property = $outputs.PSObject.Properties[$name]
        if (-not $property -or [string]::IsNullOrWhiteSpace([string]$property.Value)) {
            throw "Required deployment output '$name' is missing."
        }
    }
    return $outputs
}
