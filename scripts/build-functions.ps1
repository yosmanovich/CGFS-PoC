param(
    [Parameter(Mandatory)][string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'deployment-common.ps1')
Add-Type -AssemblyName System.IO.Compression.FileSystem
$repoRoot = Split-Path -Parent $PSScriptRoot
$outputPath = [IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Path $outputPath -Force | Out-Null

foreach ($app in @('chat_api', 'data_tool_api')) {
    $source = Join-Path (Join-Path $repoRoot 'functions') $app
    $staging = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $staging | Out-Null
    try {
        foreach ($file in @('function_app.py', 'host.json', 'requirements.txt')) {
            Copy-Item -LiteralPath (Join-Path $source $file) -Destination $staging
        }
        $sampleData = Join-Path $source 'sample_data'
        if (Test-Path -LiteralPath $sampleData) {
            Copy-Item -LiteralPath $sampleData -Destination $staging -Recurse
        }
        $packages = Join-Path $staging '.python_packages/lib/site-packages'
        Invoke-CheckedCommand python @(
            '-m', 'pip', 'install', '--disable-pip-version-check',
            '--only-binary=:all:', '--platform', 'manylinux2014_x86_64',
            '--implementation', 'cp', '--python-version', '3.11', '--abi', 'cp311',
            '--target', $packages, '-r', (Join-Path $source 'requirements.txt')
        )
        $zipPath = Join-Path $outputPath "$app.zip"
        if (Test-Path -LiteralPath $zipPath) {
            Remove-Item -LiteralPath $zipPath
        }
        [IO.Compression.ZipFile]::CreateFromDirectory($staging, $zipPath)
        Write-Host "Packaged $app -> $zipPath"
    } finally {
        Remove-Item -LiteralPath $staging -Recurse -Force
    }
}
