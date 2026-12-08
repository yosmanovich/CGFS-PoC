param([string]$PythonExecutable = 'python')

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$workflowJson = @'
import json
import pathlib
import re
import sys
import yaml

workflow_root = pathlib.Path(sys.argv[1])
repo_root = workflow_root.parent.parent
infrastructure = yaml.safe_load((workflow_root / "deploy-infrastructure.yml").read_text())
events = infrastructure.get("on", infrastructure.get(True))
option = events["workflow_dispatch"]["inputs"]["deployApplications"]
assert option["type"] == "boolean" and option["default"] is False
application_workflows = {
    "deploy-chat": "build-deploy-chatfunctionapp.yml",
    "deploy-data-tool": "build-deploy-datatoolfunctionapp.yml",
    "deploy-frontend": "build-deploy-frontend.yml",
}
groups = {infrastructure["concurrency"]["group"]}
for name, filename in application_workflows.items():
    caller = infrastructure["jobs"][name]
    assert caller["needs"] == "deploy" and caller["if"] == "inputs.deployApplications"
    assert caller["uses"] == f"./.github/workflows/{filename}"
    assert caller["with"]["environmentName"] == "${{ inputs.environmentName }}"
    assert caller["permissions"]["id-token"] == "write"
    called = yaml.safe_load((workflow_root / filename).read_text())
    called_events = called.get("on", called.get(True))
    assert called_events["workflow_call"]["inputs"]["environmentName"]["type"] == "string"
    assert "workflow_dispatch" in called_events and "push" in called_events and "pull_request" in called_events
    assert called["jobs"]["deploy"]["if"] == "github.event_name != 'pull_request'"
    group = called["concurrency"]["group"]
    assert group not in groups and "${{ github.workflow }}" not in group, "Reusable workflows must have distinct concurrency groups"
    groups.add(group)

ado_root = repo_root / ".ado"
ado = yaml.safe_load((ado_root / "deploy-infrastructure.yml").read_text())
option = next(p for p in ado["parameters"] if p["name"] == "deployApplications")
assert option["type"] == "boolean" and option["default"] is False
applications = ado["stages"][1]["${{ if eq(parameters.deployApplications, true) }}"][0]
assert applications["dependsOn"] == "Infrastructure" and applications["condition"] == "succeeded()"
ado_pipelines = (
    "build-deploy-chatfunctionapp.yml",
    "build-deploy-datatoolfunctionapp.yml",
    "build-deploy-frontend.yml",
)
assert len(applications["jobs"]) == len(ado_pipelines)
for call, filename in zip(applications["jobs"], ado_pipelines):
    standalone = yaml.safe_load((ado_root / filename).read_text())
    assert standalone["stages"][0]["jobs"] == [call], f"{filename}: chained and standalone jobs must use the same template and parameters"

frontend = yaml.safe_load((workflow_root / "build-deploy-frontend.yml").read_text())["jobs"]["deploy"]["steps"]
prepare_index = next(i for i, step in enumerate(frontend) if step.get("id") == "frontend")
upload_index = next(i for i, step in enumerate(frontend) if step.get("uses") == "Azure/static-web-apps-deploy@v1")
assert prepare_index < upload_index
github_upload = frontend[upload_index]["with"]
assert github_upload["azure_static_web_apps_api_token"] == "${{ steps.frontend.outputs.deployment-token }}"
assert github_upload["action"] == "upload" and github_upload["app_location"] == "frontend/dist"
assert github_upload["production_branch"] == "${{ github.ref_name }}"
assert "continue-on-error" not in frontend[upload_index]
ado_frontend = yaml.safe_load((ado_root / applications["jobs"][2]["template"]).read_text())["jobs"][0]["steps"]
assert ado_frontend[-2]["task"] == "AzureCLI@2" and ado_frontend[-1]["task"] == "AzureStaticWebApp@0"
ado_upload = ado_frontend[-1]["inputs"]
assert ado_upload["azure_static_web_apps_api_token"] == "$(StaticWebAppsDeploymentToken)"
assert ado_upload["cwd"] == "$(System.DefaultWorkingDirectory)/frontend" and ado_upload["app_location"] == "dist"
assert ado_upload["production_branch"] == "$(Build.SourceBranchName)"
assert "continueOnError" not in ado_frontend[-1]
for upload in (github_upload, ado_upload):
    assert upload["skip_app_build"] is True and upload["skip_api_build"] is True
    assert upload["api_location"] == "" and upload["output_location"] == ""

steps = []
for path in sorted(workflow_root.glob("*.yml")):
    workflow = yaml.safe_load(path.read_text())
    job = workflow["jobs"]["deploy"]
    assert not any(step.get("uses") == "./.github/actions/load-environment" for step in job["steps"]), f"{path}: removed action is still referenced"
    loader_index = next(i for i, step in enumerate(job["steps"]) if step.get("name") == "Load environment settings")
    login_index = next(i for i, step in enumerate(job["steps"]) if step.get("uses") == "azure/login@v2")
    assert loader_index < login_index, f"{path}: settings must be loaded before Azure login"
    for argument, variable in (("client-id", "AZURE_CLIENT_ID"), ("tenant-id", "AZURE_TENANT_ID"), ("subscription-id", "AZURE_SUBSCRIPTION_ID")):
        assert job["steps"][login_index]["with"][argument] == "${{ env." + variable + " }}", f"{path}: {argument} must use the loaded environment"
    default_shell = job.get("defaults", {}).get("run", {}).get("shell")
    for step in job["steps"]:
        if "run" in step and step.get("shell", default_shell) == "pwsh":
            steps.append({"name": step["name"], "script": step["run"]})
for call in applications["jobs"]:
    template = yaml.safe_load((ado_root / call["template"]).read_text())
    parameters = call.get("parameters", {})
    job = template["jobs"][0]
    for step in job["steps"]:
        if step.get("task") != "AzureCLI@2":
            continue
        script = step["inputs"]["inlineScript"]
        name = step["displayName"]
        for key, value in parameters.items():
            script = script.replace("${{ parameters." + key + " }}", value)
            name = name.replace("${{ parameters." + key + " }}", value)
        script = script.replace("${{ variables.resourceGroupName }}", "rg-test")
        assert not re.search(r"\$\{\{", script), "Unresolved ADO script parameters"
        steps.append({"name": "ADO: " + name, "script": script})
assert not any("static-web-apps-cli" in step["script"] for step in steps), "Frontend publishing must not depend on the CLI metadata download"
print(json.dumps(steps))
'@ | & $PythonExecutable - (Join-Path $repoRoot '.github/workflows')
if ($LASTEXITCODE -ne 0) { throw 'Workflow parsing failed; install the configuration action requirements first.' }
$steps = ($workflowJson -join [Environment]::NewLine) | ConvertFrom-Json
$calls = New-Object 'System.Collections.Generic.List[object]'
$state = @{ mode = 'success'; adoToken = '' }
$expectedRoleId = '/subscriptions/test/providers/Microsoft.Authorization/roleDefinitions/00000000-0000-0000-0000-000000000001'
$fixture = @{
    resourceGroupName = 'rg-test'
    storageAccountName = 'teststorage'
    chatFunctionAppName = 'test-chat'
    dataFunctionAppName = 'test-data'
    chatApiUrl = 'https://test-chat.azurewebsites.net'
    dataApiUrl = 'https://test-data.azurewebsites.net'
    staticWebAppName = 'test-web'
    staticWebAppUrl = 'https://generated-host.azurestaticapps.net'
    managedIdentityPrincipalId = 'test-identity'
}

function az {
    $arguments = @($args)
    $calls.Add($arguments)
    $global:LASTEXITCODE = 0
    $command = $arguments -join ' '
    if ($command -like 'role definition list *') {
        if ($arguments -contains '--custom-role-only') {
            if ($state.mode -eq 'missing-custom-role') { return '[]' }
            return @{ id = $expectedRoleId } | ConvertTo-Json
        }
        return $expectedRoleId
    }
    if ($command -like 'deployment group show *') {
        if ($state.mode -eq 'lookup-failed') { $global:LASTEXITCODE = 1; return }
        $query = $arguments[[array]::IndexOf($arguments, '--query') + 1]
        if ($query -eq 'properties.outputs') {
            $outputs = @{}
            foreach ($name in $fixture.Keys) { $outputs[$name] = @{ value = $fixture[$name] } }
            $outputs['unexpectedSecret'] = @{ value = 'must-not-be-exported' }
            if ($state.mode -eq 'missing-output') { $outputs.Remove('chatApiUrl') }
            return $outputs | ConvertTo-Json -Depth 3
        }
        return $fixture[($query -split '\.')[2]]
    }
    if ($command -like 'resource list *') { return '/subscriptions/test/resourceGroups/foundry/providers/Microsoft.CognitiveServices/accounts/test' }
    if ($command -like 'storage account keys list *') { return 'mock-storage-key' }
    if ($command -like 'staticwebapp secrets list *') { return 'mock-swa-token' }
    if (($command -like 'group create *' -and $state.mode -eq 'group-failed') -or
        ($command -like 'storage blob upload *' -and $state.mode -eq 'upload-failed')) {
        $global:LASTEXITCODE = 1
    }
}
function npm {
    $global:LASTEXITCODE = 0
    if ($state.mode -eq 'build-failed' -and $args[0] -eq 'run') { $global:LASTEXITCODE = 1 }
}
function func {
    $calls.Add(@($args))
    $global:LASTEXITCODE = 0
    if ($state.mode -eq 'publish-failed') { $global:LASTEXITCODE = 1 }
}

$testRoot = Join-Path ([IO.Path]::GetTempPath()) "cgfs-actions-tests-$([guid]::NewGuid().ToString())"
$environment = @{
    RESOURCE_GROUP = 'rg-test'
    DEPLOY_ENVIRONMENT = 'demo'
    AZURE_LOCATION = 'eastus'
    FOUNDRY_PROJECT_ENDPOINT = 'https://test.services.ai.azure.com/api/projects/test'
    FOUNDRY_ACCOUNT = 'test'
    KEY_VAULT_ROLE_NAME = 'custom-kv'
    STORAGE_BLOB_ROLE_NAME = 'custom-blob'
    STORAGE_QUEUE_ROLE_NAME = 'custom-queue'
    STORAGE_ACCOUNT_ROLE_NAME = 'custom-account'
    FOUNDRY_ROLE_NAME = 'Cognitive Services User'
    RUNNER_TEMP = $testRoot
    GITHUB_OUTPUT = (Join-Path $testRoot 'github-output')
    AZURE_STORAGE_KEY = ''
    SWA_CLI_DEPLOYMENT_TOKEN = ''
}
$previousEnvironment = @{}
New-Item -ItemType Directory -Path (Join-Path $testRoot 'dist') -Force | Out-Null
Set-Content -LiteralPath (Join-Path $testRoot 'staticwebapp.config.json') -Value '{}'
Push-Location $testRoot
try {
    foreach ($entry in $environment.GetEnumerator()) {
        $previousEnvironment[$entry.Key] = [Environment]::GetEnvironmentVariable($entry.Key, 'Process')
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
    }
    foreach ($step in $steps) {
        $state.mode = 'success'
        $messages = @(& ([scriptblock]::Create($step.script)) 6>&1)
        foreach ($message in $messages) {
            $prefix = '##vso[task.setvariable variable=StaticWebAppsDeploymentToken;issecret=true]'
            if (([string]$message).StartsWith($prefix)) {
                $state.adoToken = ([string]$message).Substring($prefix.Length)
            }
        }
    }
    $outputs = Get-Content -LiteralPath (Join-Path $testRoot 'infrastructure/deployment.json') -Raw | ConvertFrom-Json
    if ($outputs.chatApiUrl -ne $fixture.chatApiUrl -or $outputs.PSObject.Properties['unexpectedSecret']) {
        throw 'Artifact must contain flat allowlisted outputs only.'
    }
    $grant = @($calls | Where-Object { ($_ -join ' ') -like 'role assignment create *' })[0]
    if ($grant[[array]::IndexOf($grant, '--role') + 1] -ne $expectedRoleId) { throw 'Foundry grant must pass the single role ID using --role.' }
    $githubOutput = Get-Content -LiteralPath $env:GITHUB_OUTPUT
    if ($githubOutput -ne 'deployment-token=mock-swa-token' -or $state.adoToken -ne 'mock-swa-token') { throw 'Deployment tokens must reach the GitHub action output and secret ADO variable.' }
    if ($env:SWA_CLI_DEPLOYMENT_TOKEN -or $env:AZURE_STORAGE_KEY) { throw 'Deployment credentials must not leak into unrelated process environment variables.' }
    foreach ($call in $calls) {
        if ($call -contains 'mock-storage-key' -or $call -contains 'mock-swa-token') { throw 'Runtime credentials must not be passed as command arguments.' }
    }
    foreach ($case in @(
        @{ step = 'Resolve custom roles and deploy Bicep'; mode = 'missing-custom-role' },
        @{ step = 'Resolve custom roles and deploy Bicep'; mode = 'group-failed' },
        @{ step = 'Upload sample data'; mode = 'upload-failed' },
        @{ step = 'Deploy Chat Function App'; mode = 'lookup-failed' },
        @{ step = 'Deploy Data Tool Function App'; mode = 'publish-failed' },
        @{ step = 'Build frontend and prepare deployment'; mode = 'build-failed' },
        @{ step = 'Export sanitized deployment outputs'; mode = 'missing-output' },
        @{ step = 'ADO: Deploy Chat Function App'; mode = 'lookup-failed' },
        @{ step = 'ADO: Deploy Data Tool Function App'; mode = 'publish-failed' },
        @{ step = 'ADO: Build frontend and prepare deployment'; mode = 'build-failed' },
        @{ step = 'ADO: Build frontend and prepare deployment'; mode = 'lookup-failed' }
    )) {
        $state.mode = $case.mode
        $step = @($steps | Where-Object { $_.name -eq $case.step })[0]
        $failure = $null
        try { & ([scriptblock]::Create($step.script)) } catch { $failure = $_ }
        if (-not $failure) { throw "Expected explicit failure for '$($case.mode)'." }
    }
    Write-Host "PASS: opt-in orchestration on both platforms, $($steps.Count) deployment scripts, sanitized artifact, runtime credentials, and eleven failure cases (all deployment commands mocked)."
    $global:LASTEXITCODE = 0
} finally {
    foreach ($entry in $previousEnvironment.GetEnumerator()) {
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
    }
    Pop-Location
    Remove-Item -LiteralPath $testRoot -Recurse -Force
}
