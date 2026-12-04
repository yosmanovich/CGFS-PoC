param(
  [int]$ApiPort = 7071,
  [int]$WebPort = 5173
)

$ErrorActionPreference = 'Stop'

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot '..')
$chatDir = Join-Path $repoRoot 'functions\chat_api'
$frontendDir = Join-Path $repoRoot 'frontend'

$python311 = 'C:\Users\matthwilson\AppData\Local\Programs\Python\Python311'
$nodeDir = 'C:\Program Files\nodejs'

if (-not (Test-Path $chatDir)) {
  throw "chat_api folder not found at $chatDir"
}

if (-not (Test-Path $frontendDir)) {
  throw "frontend folder not found at $frontendDir"
}

if (-not (Test-Path (Join-Path $python311 'python.exe'))) {
  throw "Python 3.11 not found at $python311"
}

if (-not (Test-Path (Join-Path $nodeDir 'node.exe'))) {
  throw "Node.js not found at $nodeDir"
}

$chatCmd = "Set-Location '$chatDir'; `$env:PATH='$python311;$python311\Scripts;' + `$env:PATH; func start --port $ApiPort"
$webCmd = "Set-Location '$frontendDir'; `$env:PATH='$nodeDir;' + `$env:PATH; npm run dev -- --host 127.0.0.1 --port $WebPort"

Start-Process powershell -ArgumentList @('-NoExit', '-Command', $chatCmd) | Out-Null
Start-Process powershell -ArgumentList @('-NoExit', '-Command', $webCmd) | Out-Null

Write-Output "Started chat_api on http://127.0.0.1:$ApiPort/api/chat"
Write-Output "Started frontend on http://127.0.0.1:$WebPort/"