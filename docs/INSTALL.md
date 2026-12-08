# CGFS AI Reporting Platform — Azure Deployment Guide

## Overview

This guide deploys the CGFS AI-Driven Reporting Platform into an Azure subscription as a standalone demo. The deployment creates all required infrastructure, deploys the application code, and wires everything together.

### What Gets Deployed

| Resource | Service | Purpose |
|---|---|---|
| Resource Group | `rg-ai-demo-{env}` | Container for all resources |
| Static Web App | Free tier | React frontend (SPA) |
| Function App (chat_api) | Flex Consumption (FC1), Python 3.11 | Chat orchestration + LLM classification |
| Function App (data_tool_api) | Flex Consumption (FC1), Python 3.11 | Data query API (voucher search/profile/analyze) |
| Storage Account | Standard LRS, shared keys enabled | Identity-based Functions runtime; sample data and deployment packages |
| Cosmos DB Account | Serverless | Conversation history persistence using a Key Vault-held key |
| Key Vault | Standard | Storage connection string and Cosmos key |
| Application Insights | Log Analytics–backed | Monitoring and diagnostics |
| Managed Identity | User-assigned | Foundry, Functions runtime storage, and Key Vault reference access |

### What Is NOT Deployed

- **Azure AI Foundry / GPT-4.1 model** — This must already exist in the target subscription. The deployment references it by endpoint URL.
- **Data lake / Databricks** — The demo uses sample data in blob storage. Production would point at the gold layer.

---

## GitHub Actions

The workflows in [`.github/workflows`](../.github/workflows) mirror the four
standalone ADO pipelines:

| Workflow | Trigger | Behavior |
|---|---|---|
| [Deploy infrastructure](../.github/workflows/deploy-infrastructure.yml) | Manual | Resolve custom roles, validate/deploy Bicep as `main`, upload sample data, grant Foundry access, and save outputs; optionally build and deploy all three applications afterward |
| [Chat Function App](../.github/workflows/build-deploy-chatfunctionapp.yml) | Component changes on `main`/`develop`, PRs, or manual | Python 3.11 validation on PRs; Core Tools v4 publish on trusted pushes/manual runs |
| [Data Tool Function App](../.github/workflows/build-deploy-datatoolfunctionapp.yml) | Component changes on `main`/`develop`, PRs, or manual | Python 3.11 validation on PRs; Core Tools v4 publish on trusted pushes/manual runs |
| [Frontend](../.github/workflows/build-deploy-frontend.yml) | Component changes on `main`/`develop`, PRs, or manual | Node 22 production build on PRs; build with the deployed API URLs and publish to the existing Static Web App on trusted pushes/manual runs |

Application workflows also trigger when their own workflow file changes.
Unlike the ADO PR filters (which currently put folder names in the branch filter),
GitHub PR filters target `main`/`develop` and the relevant component paths.
**PRs never log in to Azure or deploy**, including same-repository PRs. No
`pull_request_target` workflows are used.

### GitHub one-time setup

1. Enable GitHub Actions for the repository and create a GitHub **environment**
   named `demo` under **Settings > Environments**. Restrict its deployment
   branches to trusted branches (for example `main` and `develop`) and configure
   required reviewers where appropriate. Anyone allowed to modify trusted
   deployment workflow code can exercise the configured identity's permissions.
2. In [the GitHub environment YAML](../.github/Environments/demo-variables.yml),
   define the following non-secret OIDC identity IDs:
   - `AZURE_CLIENT_ID`: application/client ID of the deployment service principal.
   - `AZURE_TENANT_ID`: Microsoft Entra tenant ID.
   - `AZURE_SUBSCRIPTION_ID`: target Azure subscription ID.
3. Add a **separate GitHub federated credential** to that Entra application.
   An existing ADO service connection's federated credential does not authorize
   GitHub. For the standard GitHub OIDC subject format, configure:
   - Issuer: `https://token.actions.githubusercontent.com`
   - Subject: `repo:<owner>/<repository>:environment:demo`
   - Audience: `api://AzureADTokenExchange`
   Use the repository's actual GitHub owner/name, not its Azure Repos URL.
4. Grant the principal the same Azure permissions as the ADO deployment identity:
   resource deployment and storage `listKeys` access, permission to read and
   assign the configured custom roles on the deployment resources, and
   role-assignment permission on the existing Foundry account. The application
   workflows additionally need Function publishing and Static Web App token
   retrieval permissions. Permissions are not bootstrapped by these workflows.
5. Review [the GitHub environment YAML](../.github/Environments/demo-variables.yml).
   All [GitHub workflows](../.github/workflows)
   load the uppercase keys in its `env:` mapping inline using PyYAML and write
   them to `GITHUB_ENV` for subsequent steps. Values must be single-line strings.
   No local configuration action is required. Settings include resource group, Azure location,
   Foundry settings, and custom role names. This is separate from the ADO
   `variables:` configuration; no ADO service connection or agent-pool setting is
   used. GitHub jobs select `ubuntu-24.04` in each workflow's `runs-on` setting.
   Credentials must not be added to this file.

No client secret, storage key, or Static Web App token is stored in GitHub
configuration. Azure login uses OIDC; runtime storage keys and deployment tokens
are masked; storage keys use process environment variables, while frontend
deployment tokens use a step output in GitHub or a secret task variable in ADO.
Only deployment
jobs receive `id-token: write`.

### Running the GitHub workflows

Commit/push these files, then use **Actions > Deploy infrastructure > Run
workflow** with `environmentName: demo`. Enable `deployApplications` to call all
three application workflows in parallel after infrastructure succeeds. It
defaults to `false`; when disabled, run the two Function workflows and the
frontend workflow separately after infrastructure succeeds. The called workflows
use the same source revision and selected environment, preserve environment
approvals, and report failures in the infrastructure workflow run. They are
skipped if infrastructure fails or is cancelled. Pushes to `main` or `develop`
deploy changed application components to `demo`; manual runs also default to
`demo`. A successful infrastructure deployment named `main` is required for all
three application workflows.

Keep GitHub and ADO deployments mutually exclusive for the same environment.
Concurrency settings prevent overlap within a workflow/ref, not between
different workflows or CI systems. The workflows deliberately execute working
Azure CLI commands rather than reproducing ADO task-schema or script errors.
Infrastructure remains manual and is never deployed by a PR.

To add another environment, add `.github/Environments/<environment>-variables.yml`, add
the choice to each workflow's manual input, and create the matching protected
GitHub environment and federated credential.

Deployment-step tests require Python with PyYAML:

```powershell
python -m pip install PyYAML==6.0.2
pwsh -File .github\tests\test-deployment-steps.ps1
```

The PowerShell test checks opt-in orchestration and template reuse on both
platforms and executes the GitHub and shared ADO application deployment scripts
with Azure CLI, Core Tools, npm, and SWA deployment mocked; it never deploys to Azure.

## Azure DevOps pipeline installation

For delivery tradeoffs, residual risks, and acceptance gates, see the
[installation risk comparison](installation_risk_comparison.md).

The implementation is in [`azure-pipelines.yml`](../azure-pipelines.yml), with
reusable [Build](../.ado/build.yml) and [Deploy](../.ado/deploy.yml) stage templates.
This is a manually queued **Azure DevOps Services** pipeline. It does not create
ADO projects, service principals, or service connections, and does not deploy
anything until the customer queues a deployment run.

### One-time customer setup

1. Import the repository, including `.ado`, `scripts`, `infra`, `functions`, and
   `frontend`, into the customer's Azure Repos or connected Git repository.
2. Verify the existing **Azure Resource Manager service connection** selects the
   intended subscription. Workload identity federation or an existing
   service-principal credential connection can be used; scripts do not call
   interactive `az login` or Microsoft Graph user lookup commands.
3. Ensure its principal has:
   - Resource creation/deployment rights, including resource-group creation in
     the selected subscription and Static Web App deployment-token retrieval.
   - Role-assignment administration rights for the deployment resources and
     existing Foundry account. Owner, or Contributor plus User Access
     Administrator at the required scopes, is a typical combination.
   - **Storage Blob Data Contributor** at a scope covering the new storage account,
     normally the subscription for this one-command bootstrap. Contributor alone
     does **not** permit the `--auth-mode login` sample-data upload.
   - Read access to the existing Foundry account, and any organizational approvals
     needed for this demo architecture. Register required resource providers in
     advance if the service connection cannot register them.
4. Confirm Microsoft-hosted `ubuntu-22.04` agents and parallel-job capacity are
   available. The agent must reach Azure management, Function deployment
   endpoints, public application endpoints, storage, Foundry, npm, and PyPI.
   An already configured equivalent Linux x64 agent pool can replace the root
   `pool` setting; it needs PowerShell 7, Azure CLI with Bicep, and support for
   the Node/Python tool-installer tasks.
5. In **Pipelines > New pipeline > Existing Azure Pipelines YAML file**, select
   `/azure-pipelines.yml`. Authorize this pipeline to use the existing service
   connection. Keep that authorization restricted to trusted pipelines.
6. Select **Run pipeline** and supply:

   | Parameter | Value |
   |---|---|
   | `deploy` | `true` for install; `false` for build-only validation |
   | `azureServiceConnection` | Exact existing ADO service connection name |
   | `environmentName` | 2-10 lowercase letters/digits; stable across reruns |
   | `location` | Region supporting the template's services and Flex Consumption |
   | `staticWebAppLocation` | Static Web Apps-supported region; default `eastus2` |
   | `foundryProjectEndpoint` | Existing HTTPS project endpoint ending in `/api/projects/<project>` |
   | `foundryResourceId` | Full existing Foundry account ARM resource ID |
   | `foundryAgentName` | Existing agent in the target project |
   | `foundryClassificationModel` | Actual existing model deployment name |

   Replace every `configure-for-deployment` placeholder for a deployment. They may
   remain unchanged for a build-only run, which does not use a service connection.
   Do not put credentials in runtime parameters, YAML, or the repository.

### What a run performs

- **Build:** selects Python 3.11 and Node 22; runs mocked deployment regressions;
  packages both Functions with Linux x64 Python dependencies and required sample
  data; validates the frontend production build; publishes ZIPs with source
  revision and SHA-256 manifest. Local settings and developer virtual environments
  are not included. Unavailable compatible dependency wheels fail the build.
- **Deploy:** verifies artifact hashes/revision, validates Bicep, provisions
  infrastructure, grants the application identity Foundry access, uploads the
  supplied sample data using the service connection, and adds the actual generated
  Static Web App origin to both Function Apps' CORS settings.
  The deployment job installs the tested Bicep CLI version `v0.48.1`.
- Uses **AzureFunctionApp@2 with `isFlexConsumption: true`** for the separate
  backend packages. It does not use `WEBSITE_RUN_FROM_PACKAGE`, unsupported Flex
  app settings, or a silent fallback to a different deployment method.
- Configures both apps to resolve Key Vault references using their user-assigned
  identity; it does not grant personal Key Vault access to an interactive user.
- Rebuilds the frontend from the same revision **after infrastructure deployment**
  so the production bundle contains the actual chat and attachment API URLs.
  The earlier Build-stage frontend output is validation-only, not the deployed
  environment-specific bundle. The existing SPA configuration is copied into
  `dist`. The GitHub workflow uses `Azure/static-web-apps-deploy@v1`; the shared
  ADO frontend job uses `AzureStaticWebApp@0`. Both upload the already-built
  `dist` directory to production, skip application/API builds in the upload
  client, and receive a runtime deployment token through a masked step output
  or secret task variable, not a command-line argument or published artifact.
  This avoids the SWA CLI's separate StaticSitesClient metadata/binary download,
  which can fail before upload with "Could not load StaticSitesClient metadata
  from remote." Linux agents need Docker and access to Microsoft Container
  Registry (`mcr.microsoft.com`) for the official deployment client.
- Runs bounded readiness/smoke checks for the website, known sample voucher from
  the uploaded blob (not a silent bundled-data fallback), a completed chat with a
  nonempty model response, conversation history, and a small Blob-backed attachment.
  The sample JSON has case-distinct keys, so verification requires PowerShell 7.
  Smoke tests create a test conversation and a small attachment in the demo data
  services; their retention/cleanup remains customer-owned.
- Only a passing run publishes an **Installation verified** summary with the live
  URL. The `application` artifact contains backend packages and their build
  manifest. The `deployment` artifact retains sanitized deployment outputs and
  the manifest for troubleshooting, including after a later-stage failure.

After setup, installation requires only queuing the pipeline and satisfying any
customer-managed ADO approvals. No separate role-grant, upload, publish, or CORS
commands are needed when prerequisites are met.

### Standalone Data Tool Function deployment

The standalone pipelines select their agent pool and image using `AgentPoolName`
and `AgentVmImage` in the environment variable template. They use the standard
Microsoft-hosted `Azure Pipelines` pool with `ubuntu-24.04`, subject to your
organization's hosted parallel-job entitlement. The optional
`GitHub-hosted Agents` pool requires a pool-specific image such as
`ubuntu-24.04-8-core` and is billed per minute with no free tier. See
[GitHub-hosted agents](https://learn.microsoft.com/azure/devops/pipelines/agents/github-hosted)
for supported labels and image rollout availability.

The [Data Tool Function pipeline](../.ado/build-deploy-datatoolfunctionapp.yml)
requires a successful infrastructure deployment named `main`. It selects Python
3.11 and Node.js 22, installs Azure Functions Core Tools v4 (`func`) using npm,
and verifies the CLI is available before publishing. The hosted agent needs
access to npm and the Core Tools download endpoints in addition to Azure.
The deployment step fails if the Function App output is missing or publishing
returns a nonzero exit code.

### Infrastructure-only pipeline

Create a separate pipeline using `/.ado/deploy-infrastructure.yml` to provision or
update infrastructure without building or publishing either Function App or the
frontend by leaving `deployApplications` disabled (the default). It is manually
queued and has no dependency on application Build stages or artifacts.
To build and publish all three applications in the same run, enable **Build and
deploy all three applications after infrastructure succeeds** when queuing it.
This adds an `Applications` stage that depends on successful completion of the
entire `Infrastructure` stage, including sample-data upload, Foundry access, and
output publication. The three application jobs run in parallel using the same
source revision and environment variables as infrastructure. They reuse the
[Function job template](../.ado/templates/function-app-job.yml) and
[frontend job template](../.ado/templates/frontend-job.yml) used by the standalone
application pipelines. No extra pipeline IDs, REST calls, or queue permissions
are required; authorize the infrastructure pipeline's service connection for
application publishing as well. A failed or cancelled infrastructure stage
prevents the application stage from running. Application failures fail the run
but do not roll back infrastructure or other successful deployments.

Configure the service connection, resource group name,
environment name, location, Foundry project endpoint, and `foundryAccount` in
[`demo-variables.yml`](../.ado/Environment/demo-variables.yml).

Authorize the new pipeline to use the service connection. The same Azure
infrastructure provisioning permissions and existing Foundry project, model, and agent prerequisites
apply. The infrastructure-only agent needs PowerShell 7, Azure CLI, and access
to Azure management, storage, and the Bicep CLI download; Node and Python builds
are not required unless `deployApplications` is enabled. With it enabled, the
application jobs also need Node.js 22, Python 3.11, npm/PyPI access, and Azure
Functions Core Tools download and application deployment endpoint access.
The service connection also needs **Storage Blob Data Contributor** on the
target storage account (or inherited from its resource group/subscription) and
permission to create role assignments on the existing Foundry account.

The pipeline uses `AzureResourceManagerTemplateDeployment@3` at resource-group
scope with incremental deployment mode and deployment name `main`.
The task's `location` input specifies the resource group location independently
of the Bicep `location` override; both use the configured `Location` variable.
Before deployment, the pipeline resolves these existing custom role names from
the environment variable template to full role definition resource IDs:

| Variable | Managed identity assignment scope |
|---|---|
| `keyVaultSecretsUserRoleName` | Key Vault |
| `StorageBlobDataOwnerName` | Storage account (blob access) |
| `StorageQueueDataContributorName` | Storage account (queue access) |
| `StorageAccountContributorName` | Storage account (management access) |

The service connection must be able to read those custom role definitions, and
their assignable scopes must cover the deployed resources. Resolution fails for
missing, ambiguous, or non-custom roles; there is no built-in-role fallback in
this pipeline. The custom roles must provide the permissions required by the app;
their names alone do not guarantee that. Switching from built-in to custom roles
creates new role assignments; incremental deployment does not remove old grants.
Review and remove superseded grants separately after verifying access.

The task loads [`infra/main.bicep`](../infra/main.bicep) and
[`infra/main.bicepparam`](../infra/main.bicepparam). It overrides `environmentName`,
`location`, `foundryProjectEndpoint`, and the four resolved role IDs; agent, model, credential
mode, and Static Web App location use the Bicep parameter file or template defaults.
Other callers of the Bicep template retain the existing built-in role defaults
unless they explicitly supply the new role definition parameters. The separate
Foundry grant remains **Cognitive Services User**.
After deployment, two separate steps use the saved Bicep outputs:

1. Create the `data-files` container if needed and upload `invoices.json` using
   `--auth-mode login`. Reruns **overwrite the supplied sample-data blob**.
2. Grant the deployed managed identity **Cognitive Services User** on the
   existing Foundry account identified by `foundryAccount`. The pipeline looks
   up its full ARM resource ID in the service connection's selected subscription,
   independently of the application's resource group. No match or multiple
   matches fail the step; cross-subscription Foundry accounts are not resolved.
   The grant uses the identity's object ID without requiring a Graph lookup.

Bicep configures both Function Apps' CORS allowed origins using the deployed
Static Web App's actual HTTPS default hostname, matching `staticWebAppUrl`.
No separate post-deployment CORS command is needed for that origin.
A successful run publishes resource names, endpoints,
and identity information as `deployment.json` in the `infrastructure` artifact.
Before publishing, an Azure CLI step queries deployment `main` and writes the
file to `$(deploymentOutputs)`, creating its parent directory as needed. Only an
explicit allowlist of required non-secret outputs is exported as flat name/value
pairs. Missing outputs or failed queries stop the step instead of publishing an
incomplete artifact.
It does not publish an application-ready verification summary or run application
smoke tests: newly provisioned apps still need application code deployment.

Use the same subscription, resource group, and `environmentName` as the full installation pipeline
to target the same resources. Do not run these pipelines concurrently for the
same environment. Existing app configuration is reapplied from Bicep; this is not
a read-only infrastructure check.

### Reruns, scope, and verification limits

Use the same subscription and `environmentName` to update the same resources.
A rerun rebuilds/redeploys both apps and **overwrites the supplied sample blob**;
it does not delete the resource group or conversation history. Do not run
concurrent deployments for the same environment. Changing the environment name
creates another billable environment. There is no automatic destructive rollback.

This preserves the current **standalone demo** infrastructure, including public
endpoints, anonymous application APIs, shared-key-enabled storage, and Key
Vault-held data-service keys. The template does **not** create a VNet/private
endpoints or enforce identity-only Cosmos access. Flex always-ready instances can
incur charges. This pipeline is not production hardening or a policy bypass.
The existing Foundry project/model/agent are prerequisites; it does not provision
them or rewrite existing agent tool definitions for new endpoints.

On failure, review the first failed task and customer-side Azure diagnostics;
resolve permissions, policy, reachability, model configuration, or dependency
issues before re-queuing. Native command failures stop the run, and required
data/model fallbacks cannot produce a successful smoke result. Role propagation
can require a later rerun after permissions take effect.

Local regression checks can be run without Azure changes:

```powershell
pwsh -NoProfile -File .\scripts\test-pipeline.ps1
```

These mock Azure, pip installation, and HTTP calls; they do not prove access to
the customer's ADO project or subscription. The customer's first live pipeline
run is still required to validate ADO task execution and Azure provisioning.

---

## Customer-led installation support estimate

The [installation support backlog](install_support_work_items.csv) contains user
stories and tasks for a customer-operated installation. The customer runs all
commands, owns approvals and credentials, and accepts the environment. Our team
provides readiness review, guidance, attended troubleshooting, validation support,
and handover; we do not perform the installation on the customer's behalf.

### How to use the estimates

- Estimates are **our support person-hours**, not customer labor, Azure charges,
  automated deployment duration, or elapsed project time. Sum **Task** rows only;
  User Story rows intentionally have blank estimates to avoid double counting.
- Filter `Scope` to `Base` for the core installation; `Optional` covers custom-domain
  support separately. Low/expected/high are judgment-based planning scenarios,
  not measured durations or a contractual maximum.
- References and parent references identify the story/task hierarchy.
  `Depends On` identifies prerequisite tasks; these local references are not Azure
  DevOps IDs. This is a planning CSV, not a direct import using the separate V1
  Azure DevOps backlog schema.
- Each task estimates one supporting specialist's active effort, including its
  preparation, meeting attendance, evidence review, and follow-up. If additional
  specialists attend the same session, add their person-hours rather than treating
  meeting duration as the total effort.

### Planning assumptions and exclusions

- One standalone demo environment, one repository revision, an experienced customer
  installer, and available customer subscription/network administrators.
- An existing usable Foundry project and model deployment. The model name must
  match the selected deployment rather than an assumed guide or script default.
- One installation cycle using either the approved scripted path or manual path,
  with bounded configuration troubleshooting and one acceptance retest. These
  paths are alternatives, not separately chargeable full installations.
- Supplied sample data only. Production data migration, Databricks integration,
  enterprise authentication, production hardening, new network architecture,
  application/infrastructure code remediation, and new Foundry provisioning are
  excluded and require separate estimates.
- Post-install support includes up to three active person-hours during the five
  business days after acceptance; it is not continuous staffing or an SLA.
- Approval, access provisioning, DNS/role propagation, unattended deployment, and
  customer scheduling waits are excluded from effort but can extend elapsed time.

**Readiness gate:** Confirm the selected repository revision, model configuration,
deployment method, and actual storage/network/authentication baseline before
scheduling. The pipeline implementation above corrects the former deployment-output
handling and interactive-user assumptions. It does not add private endpoints or
identity-only data services. Blocking policy or architecture changes still require
separate agreement and estimates.

Use the task-level expected total as the baseline and reserve **25% of base expected
support hours** as a separate contingency for ordinary installation variability.
Do not add contingency to the high scenario as well. Optional custom-domain effort
is additional. These are preliminary estimates to confirm at the readiness gate.

| Support scope | Low hours | Expected hours | High hours |
|---|---:|---:|---:|
| Base: 9 stories / 25 tasks | 17.25 | 35 | 58.5 |
| Optional custom domain: 1 story / 2 tasks | 1 | 2 | 4 |

**Recommended base planning allowance: 43.75 support person-hours** (35 expected
plus 8.75 contingency), approximately **5.5 eight-hour person-days**. This is not
an elapsed installation schedule. With optional custom-domain support, the expected
planning allowance is **45.75 hours**, before any separately agreed optional-work
contingency.

---

## Alternative estimate: customer-run ADO pipeline installation

The [ADO pipeline implementation estimate](ado_pipeline_install_estimate.csv)
is an **alternative delivery approach**, not an addition to the manual-install
support backlog above. It estimates our work to build deployment automation
remotely, test it in our nonproduction environment, deliver reusable source to the
customer, and support customer adoption. The implementation and customer setup
instructions are now provided in the pipeline installation section above; these
figures remain planning allowances, not evidence of a live customer deployment.

### Intended customer experience and deliverables

After one-time source import, YAML pipeline registration, parameter configuration,
and authorization of their existing service connection and agent pool, the customer
selects **Run pipeline**. One entry pipeline performs preflight, infrastructure
deployment, required identity/configuration and sample-data setup, both Function
App deployments, frontend deployment, automated smoke checks, and a final URL and
deployment summary. No individual Azure installation commands should be needed
on the successful path. Customer-managed approval checks may still pause a run.

The estimated delivery includes:

- ADO YAML entry pipeline and only the supporting templates needed for one
  environment and deployment method.
- Pipeline-safe changes to the existing installation script, portable packaging,
  parameter examples, and focused regression/smoke checks.
- A versioned source handoff with permissions and agent prerequisites, onboarding
  and rerun instructions, and nonproduction rehearsal evidence.
- Remote customer onboarding, first-run support, one configuration retest,
  knowledge transfer, and bounded post-handoff support.

### Estimate basis

- The customer already has ADO and a working Azure service connection backed by
  their service principal. **Creating ADO, the principal, or the connection is not
  included or required anew.** Customer administrators import the source and
  authorize the delivered pipeline to use their existing resources.
- Existing resource deployment capability does not establish permission to create
  role assignments, access blob data, read deployment tokens, or grant access on
  the existing Foundry resource. We provide checks and guidance; the customer
  supplies any additional rights or pre-provisioned assignments before running.
  A successful pipeline must not defer required role grants to manual install steps.
- One agreed standalone demo environment, one repository revision, one compatible
  and already available agent pool/OS, and one supported deployment method per
  component. Existing Foundry/model and any required agent configuration are
  customer prerequisites. Dependencies and deployment endpoints must be reachable
  from the selected agents.
- Our existing nonproduction ADO/Azure test environment and suitable Foundry
  dependency are available for remote development and rehearsal. We do not need
  customer credentials or direct access to their ADO project. The customer runs
  final environment validation and shares sanitized evidence.
- Unlike the support-only estimate, this includes directly coupled deployment
  script fixes: output extraction, service-principal compatibility, native-command
  failure handling, safe repeat runs, and clean-agent packaging. It does not just
  wrap an unmodified interactive script in YAML.
- Existing application and infrastructure behavior is preserved except for agreed
  deployment-critical corrections. New private networking or agent-pool
  provisioning, policy redesign, production hardening, application features, new
  Foundry provisioning, custom DNS, multi-environment promotion, load/security
  certification, automatic destructive rollback, and ongoing pipeline maintenance
  are excluded.
- Customer support includes one onboarding, one first installation, one
  configuration retest, and up to three active post-handoff support hours over
  five business days after acceptance. Additional customer-specific remediation
  or onboarding cycles require re-estimation.
- All numeric columns are **our person-hours**, including engineering as well as
  support. Customer labor, unattended run time, approval waits, licenses, and Azure
  consumption are excluded. Sum Task rows only; story estimates are blank.
  Semicolon-separated dependencies are local references, not ADO work item IDs.
  The CSV is a planning estimate rather than a direct ADO import file.

**Customer-directed revision:** Engineering and testing together have an
**8-hour planning allowance**, allocated as 6 hours for engineering and 2 hours
for validation. Task allocations divide this allowance; they are not a revised
bottom-up feasibility estimate. Their low/expected/high values are identical to
show the fixed allowance rather than imply an independently assessed range.
Documentation/delivery remains at 6 expected hours. Customer support is revised
to **8 expected hours**: 1 hour for onboarding, 2 hours for the first run, 2 hours
for configuration retest and handover, and 3 hours for post-handoff support.

The stories and acceptance criteria remain the intended scope. The reduced
allowance does not establish that all script remediation, automation, and testing
can be completed in eight hours. Confirm feasibility at readiness; if the allowance
is insufficient, agree additional effort or scope changes before proceeding.

Apply a separate **25% contingency to the expected total**, not additionally to
the high scenario. This alternative replaces overlapping work in the original
support estimate; do not add both estimates together.

| Our effort category | Low hours | Expected hours | High hours |
|---|---:|---:|---:|
| Pipeline and deployment-script engineering allowance | 6 | 6 | 6 |
| Automated checks and remote rehearsal allowance | 2 | 2 | 2 |
| Documentation and source handoff | 3 | 6 | 9 |
| Customer adoption and bounded support | 7 | 8 | 16 |
| **Total: 10 stories / 27 tasks** | **18** | **22** | **33** |

**Revised planning allowance: 27.5 person-hours** (22 expected plus 5.5
contingency), approximately **3.4 eight-hour person-days**. This is effort, not
an elapsed delivery commitment.

The expected total comprises **14 hours of one-time engineering, validation, and
delivery** plus **8 hours of customer onboarding, first-run, and follow-up
support**. Compared with the manual alternative's 35 expected support hours, this
reduces the initial customer-facing support allowance by 27 hours but adds the
one-time automation investment. The 8-hour allowance is not a measured cost per
future pipeline run; subsequent environment onboarding and maintenance are not
estimated here.

---

## Prerequisites

### Tools Required

| Tool | Version | Install |
|---|---|---|
| Azure CLI | 2.60+ | `winget install Microsoft.AzureCLI` |
| PowerShell | 7+ | `winget install Microsoft.PowerShell` |
| Node.js | 22.x | `winget install OpenJS.NodeJS.LTS` |
| Python | 3.11.x | `winget install Python.Python.3.11` |
| Bicep CLI | 0.25+ | Bundled with Azure CLI (`az bicep install`) |
| Azure Functions Core Tools | 4.x; manual Step 5 only | `winget install Microsoft.Azure.FunctionsCoreTools` |

### Azure Requirements

1. An Azure subscription with Owner or Contributor + User Access Administrator roles
2. An existing Azure AI Foundry endpoint with a GPT-4.1 model deployed
3. The deploying user must be logged in: `az login`
4. A target region (e.g., `eastus`, `eastus2`)

### Collect Before Starting

| Parameter | Description | Example |
|---|---|---|
| `location` | Azure region | `eastus` |
| `environmentName` | Short name for this deployment (lowercase, alphanumeric) | `demo` |
| `foundryProjectEndpoint` | Full Foundry project endpoint URL | `https://foundry-cgfs-dev-eastus.services.ai.azure.com/api/projects/cgfs-data-chat` |
| `foundryClassificationModel` | Model deployment name | `gpt-4.1` |

---

## Quick Start (One Command)

```powershell
# 1. Log in and select the TARGET subscription (not a policy-restricted one)
az login
az account set --subscription "<target-subscription-id>"

# 2. From the repo root, stand up everything
.\scripts\deploy.ps1 `
  -Location "eastus2" `
  -EnvironmentName "demo" `
  -FoundryProjectEndpoint "https://foundry-cgfs-dev-eastus.services.ai.azure.com/api/projects/cgfs-data-chat" `
  -FoundryClassificationModel "gpt-4.1" `
  -FoundryAgentName "<existing-agent-name>" `
  -FoundryResourceId "/subscriptions/<sub>/resourceGroups/<rg>/providers/Microsoft.CognitiveServices/accounts/<foundry-account>"
```

`-FoundryResourceId` is optional but recommended — with it the script auto-grants the
managed identity `Cognitive Services User` on the Foundry resource. Without it, the
script prints the identity and you must grant that role by hand.

This single script:
1. Creates the resource group
2. Deploys all Azure infrastructure via Bicep (VNet, private endpoints, identity-only storage)
3. Uploads sample data to blob storage using the deploying principal (required;
   the principal needs Storage Blob Data Contributor and a reachable storage endpoint)
4. Grants the managed identity `Cognitive Services User` on Foundry (only if `-FoundryResourceId` is passed)
5. Builds the frontend with production API URLs
6. Deploys both Function Apps using Linux-compatible Python packages
7. Deploys the Static Web App
8. Outputs the live application URL

Deployment duration depends on package downloads, Azure provisioning, and access
propagation. Native command failures stop the script. Its `Infrastructure` and
`Frontend` stages are also callable independently by the pipeline.

---

## Step-by-Step (Manual)

### Step 1: Deploy Infrastructure

```powershell
$env = "demo"
$location = "eastus"
$rg = "rg-ai-demo-$env"

az group create --name $rg --location $location

az deployment group create `
  --resource-group $rg `
  --template-file infra/main.bicep `
  --parameters infra/main.bicepparam `
  --parameters environmentName=$env `
  --parameters location=$location `
  --parameters foundryProjectEndpoint="<your-foundry-endpoint>"
```

### Step 2: Upload Sample Data

```powershell
$storageAccount = az deployment group show `
  --resource-group $rg `
  --name main `
  --query "properties.outputs.storageAccountName.value" -o tsv

az storage container create `
  --account-name $storageAccount `
  --name data-files `
  --auth-mode login

az storage blob upload `
  --account-name $storageAccount `
  --container-name data-files `
  --name invoices.json `
  --file functions/data_tool_api/sample_data/invoices.json `
  --auth-mode login
```

### Step 3: Grant Foundry Access

The managed identity needs `Cognitive Services User` role on the AI Foundry resource:

```powershell
$identityPrincipalId = az deployment group show `
  --resource-group $rg `
  --name main `
  --query "properties.outputs.managedIdentityPrincipalId.value" -o tsv

# Replace with your Foundry resource ID
$foundryResourceId = "/subscriptions/<sub-id>/resourceGroups/<rg>/providers/Microsoft.CognitiveServices/accounts/<foundry-account>"

az role assignment create `
  --assignee $identityPrincipalId `
  --role "Cognitive Services User" `
  --scope $foundryResourceId
```

### Step 4: Build and Deploy Frontend

```powershell
$chatApiUrl = az deployment group show `
  --resource-group $rg `
  --name main `
  --query "properties.outputs.chatApiUrl.value" -o tsv

cd frontend
$env:VITE_CHAT_API_URL = "$chatApiUrl/api/chat"
$env:VITE_CHAT_ATTACHMENTS_URL = "$chatApiUrl/api/chat/attachments"
npm ci
npm run build
cd ..

$swaName = az deployment group show `
  --resource-group $rg `
  --name main `
  --query "properties.outputs.staticWebAppName.value" -o tsv

$swaToken = az staticwebapp secrets list `
  --name $swaName `
  --query "properties.apiKey" -o tsv

npx @azure/static-web-apps-cli deploy frontend/dist `
  --deployment-token $swaToken `
  --env production
```

### Step 5: Deploy Function Apps

```powershell
$chatAppName = az deployment group show `
  --resource-group $rg `
  --name main `
  --query "properties.outputs.chatFunctionAppName.value" -o tsv

$dataAppName = az deployment group show `
  --resource-group $rg `
  --name main `
  --query "properties.outputs.dataFunctionAppName.value" -o tsv

cd functions/chat_api
func azure functionapp publish $chatAppName --python
cd ../..

cd functions/data_tool_api
func azure functionapp publish $dataAppName --python
cd ../..
```

### Step 6: Verify

```powershell
$swaUrl = az deployment group show `
  --resource-group $rg `
  --name main `
  --query "properties.outputs.staticWebAppUrl.value" -o tsv

Write-Host "Application URL: $swaUrl"
```

---

## Post-Deployment Configuration

### CORS

The Bicep template configures CORS on both Function Apps to allow the Static Web App origin. If the URL changes, update:

```powershell
az functionapp cors add --name $chatAppName --resource-group $rg --allowed-origins "https://new-url.azurestaticapps.net"
```

### Custom Domain

To add a custom domain to the Static Web App:

```powershell
az staticwebapp hostname set --name $swaName --hostname "cgfs-demo.state.gov"
```

### Environment Variables

All secrets are stored in Key Vault. Function Apps reference them via Key Vault references (`@Microsoft.KeyVault(...)`). To update a secret:

```powershell
az keyvault secret set --vault-name "kv-cgfs-$env" --name "cosmos-key" --value "<new-value>"
```

The Function App will pick up the new value within ~24 hours, or immediately on restart.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Azure Resource Group                       │
│                                                              │
│  ┌──────────────┐    ┌──────────────┐   ┌──────────────┐   │
│  │ Static Web   │───▶│ Function App │──▶│ Function App │   │
│  │ App (React)  │    │ (chat_api)   │   │ (data_tool)  │   │
│  └──────────────┘    └──────┬───────┘   └──────┬───────┘   │
│                             │                   │            │
│                     ┌───────▼───────┐   ┌──────▼───────┐   │
│                     │  AI Foundry   │   │ Storage Acct  │   │
│                     │  (GPT-4.1)    │   │ (sample data) │   │
│                     └───────────────┘   └──────────────┘   │
│                                                              │
│  ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   │
│  │  Cosmos DB   │   │  Key Vault   │   │  App Insights │   │
│  │ (serverless) │   │  (secrets)   │   │ (monitoring)  │   │
│  └──────────────┘   └──────────────┘   └──────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

---

## Cleanup

To delete a resource group and **permanently purge its Key Vaults**, use
[`scripts/remove-environment.ps1`](../scripts/remove-environment.ps1).
Preview the targets first:

```powershell
az account show --query "{Subscription:name,Id:id}" --output table
.\scripts\remove-environment.ps1 -WhatIf
```

Remove `-WhatIf` to proceed with an interactive confirmation. This deletes
**everything in the specified resource group** and permanently destroys the
vaults' recoverable secrets, keys, and certificates. A Foundry account in a
different resource group is not deleted.

The script uses the **current Azure CLI subscription** and reads
`resourceGroupName` from [the environment configuration](../.ado/Environment/demo-variables.yml),
relative to the script rather than the shell's working directory. Select the
intended subscription with `az account set --subscription "<subscription-id>"`
before running it. The resolved subscription and resource group are displayed.
Use `-ConfigurationPath "<path>"` to select another configuration file. The
resource group must be one literal `name: resourceGroupName` / `value:` entry
(unquoted, single-quoted, or double-quoted); pipeline expressions and other YAML
structures are rejected rather than evaluated for this destructive operation.

The script inventories active and already soft-deleted vaults belonging to that
exact resource group before deletion, waits for resource group deletion, and
purges the matching vaults. It can be rerun after a partial failure even when the
resource group no longer exists. It does not purge unrelated vaults or other
resource types' soft-deleted data.

Authenticate with `az login` first. The identity needs resource group deletion,
Key Vault inventory (including subscription-level deleted-vault listing), and
purge permissions. Purge protection cannot be bypassed: an active protected vault
stops the script before deletion, and already deleted protected vaults cannot be
purged before retention expires. Resource locks or authorization failures stop
cleanup with an explicit error. No Azure operations are performed by `-WhatIf`
other than read-only inventory calls.

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| Chat API returns 500 | Managed identity can't reach Foundry | Verify role assignment: `az role assignment list --assignee $identityPrincipalId` |
| "Configure FOUNDRY settings" in chat | `FOUNDRY_PROJECT_ENDPOINT` not set | Check Function App settings: `az functionapp config appsettings list --name $chatAppName` |
| Frontend shows "Unable to reach assistant" | CORS not configured | Verify: `az functionapp cors show --name $chatAppName` |
| Data tool returns empty results | Sample data not uploaded | Check blob: `az storage blob list --account-name $storageAccount --container-name data-files` |
| Slow cold starts | Consumption plan cold start (~10s) | Normal for demo. Premium plan for production. |
| Python version mismatch | Function App not on 3.11 | Verify: `az functionapp config show --name $chatAppName --query "linuxFxVersion"` |
