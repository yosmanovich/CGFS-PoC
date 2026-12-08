# ai-demo-mvp

Azure chat MVP monorepo with:
- React frontend chat client
- Azure Function (`chat_api`) to broker chat requests
- Azure Function (`data_tool_api`) to expose storage-backed data retrieval tools
- Azure AI Foundry model integration path
- Cosmos DB chat thread + async operation state storage
- Attachment upload pipeline to Azure Blob Storage (with local fallback)

For a customer-run Azure DevOps installation, import
[`azure-pipelines.yml`](azure-pipelines.yml) and follow the
[pipeline setup instructions](docs/INSTALL.md#azure-devops-pipeline-installation).
For infrastructure with optional application builds and publishing, use the
[ADO infrastructure pipeline](.ado/deploy-infrastructure.yml) or
[GitHub infrastructure workflow](.github/workflows/deploy-infrastructure.yml) and the
[infrastructure-only instructions](docs/INSTALL.md#infrastructure-only-pipeline).

## Repo Structure

- `frontend/` React + Vite client
- `functions/chat_api/` Python Azure Function for chat orchestration
- `functions/data_tool_api/` Python Azure Function for tool calls
- `shared/` shared contracts and helper modules
- `docs/` architecture and setup notes

## Deployment identity and pipeline setup

Complete this setup before running the [ADO pipelines](.ado) or
[GitHub workflows](.github/workflows). Both use Microsoft Entra workload identity
federation (OIDC), so no client secret is needed. You can use one app registration
with separate federated credentials for ADO and GitHub; separate registrations
per platform/environment provide stronger isolation.

### 1) Create an app registration

1. In the [Azure portal](https://portal.azure.com), select the directory that
   owns the target subscription.
2. Open **Microsoft Entra ID > App registrations > New registration**.
3. Enter a deployment-specific name, for example `cgfs-demo-deployment`.
4. Select **Accounts in this organizational directory only (Single tenant)**.
   Leave the redirect URI blank and select **Register**.
5. On **Overview**, copy **Application (client) ID** and **Directory (tenant) ID**.
   The corresponding service principal appears under **Enterprise applications**.

The app registration defines the identity and its federation settings; its
service principal receives Azure RBAC permissions. Do not confuse the
application/client ID with either the app registration's object ID or the
enterprise application's service-principal object ID.

The person performing setup needs permission to create app registrations,
manage that app's federated credentials, assign Azure roles, and administer ADO
service connections. These are separate permissions; involve the appropriate
Entra, Azure, and ADO administrators if needed.

### 2) Retrieve the tenant, subscription, and client IDs

| Value | Where to find it |
|---|---|
| Tenant ID | **Microsoft Entra ID > Overview > Tenant ID**, or the app registration's **Directory (tenant) ID** |
| Subscription ID and name | **Subscriptions > target subscription > Overview** |
| Client ID | **App registrations > your deployment app > Overview > Application (client) ID** |
| Service-principal object ID | **Enterprise applications > your deployment app > Overview > Object ID**; used for role assignments, not Azure login's client ID |

Alternatively, run these Azure CLI commands locally in PowerShell, replacing
the placeholders with your values:

```powershell
az login --tenant "<tenant-id>"
az account set --subscription "<subscription-id>"
az account show --query "{subscriptionId:id,subscriptionName:name,tenantId:tenantId}" --output json
az ad app show --id "<application-client-id>" --query "{clientId:appId,applicationObjectId:id}" --output json
az ad sp show --id "<application-client-id>" --query "{clientId:appId,servicePrincipalObjectId:id}" --output json
```

The app registration's Overview page is the preferred client-ID lookup. If you
only know its display name, use `az ad app list --display-name
"cgfs-demo-deployment" --query "[].{name:displayName,clientId:appId}" --output
table` and verify the result; display names are not unique.

### 3) Grant the service principal deployment and RBAC permissions

Creating an app registration or federated credential does **not** grant Azure
access. An Azure administrator must open the appropriate scope's
**Access control (IAM) > Add role assignment**, choose **User, group, or service
principal**, and select the deployment application's service principal.

For a demo bootstrap that creates a resource group, a typical permission set is:

| Role | Scope and purpose |
|---|---|
| **Contributor** | Target subscription: create the resource group and deploy/update the infrastructure and application assets, including storage key and Static Web App deployment-token retrieval |
| **Role Based Access Control Administrator** (or **User Access Administrator**) | Scope covering the deployed resources: allow the pipeline to create the managed identity's RBAC assignments; Contributor alone cannot assign roles |
| **Reader** plus role-assignment administration | Existing Foundry account if it is outside the preceding scopes: discover the account and grant the application's managed identity its configured Foundry role |

Subscription-wide deployment and role-assignment rights are powerful. Use them
only when approved for bootstrap; prefer a pre-created resource group and
narrower role scopes where the pipeline's resource-group creation step is also
accounted for. Permissions on the new resource group do not cover a Foundry
account in another resource group. If subscription-level assignments already
cover that account, additional account-level assignments are unnecessary.

The four configured custom roles for Key Vault and Storage must already exist
and be assignable at the deployment scopes. The pipelines resolve and assign
them; they do not create the role definitions. Their variable values are role
**names**, not the deployment service principal's roles or IDs. Ensure required
resource providers are registered, or that the deployment identity can register
them. If using a deployment path that uploads blobs with `--auth-mode login`,
also grant the deployment principal **Storage Blob Data Contributor** at the
storage scope; the standalone infrastructure pipelines currently use a storage
key instead.

Azure resource permissions are configured through **IAM**, not the app
registration's **API permissions** page. No Microsoft Graph application
permissions or client secret are required for these pipeline logins. The
deployed application's managed identity is separate from this deployment
service principal and receives its runtime roles during deployment.

### 4) Create the ADO service connection and federated credential

Use the existing app registration rather than creating another identity:

1. In Azure DevOps, open **Project settings > Pipelines > Service connections >
   New service connection > Azure Resource Manager**.
2. Select **App registration or Managed identity (manual)** and
   **Workload identity federation**. Labels can vary with the ADO UI.
3. Enter a service connection name, for example `cgfs-demo-deployment`, select
   **Azure Cloud**, and enter the **Directory (tenant) ID**.
4. Select **Subscription** scope. Enter the subscription ID/name and the
   deployment app's **Application (client) ID**. This must be the same principal
   to which you granted the Azure permissions above.
5. Copy ADO's generated **Issuer** and **Subject identifier** exactly, and select
   **Keep as draft** if offered. Leave **Grant access permission to all
   pipelines** unchecked.
6. In Azure portal, open **App registrations > your deployment app >
   Certificates & secrets > Federated credentials > Add credential**.
7. Select **Other issuer**, paste the issuer and subject from ADO, choose
   **Explicit subject identifier** if prompted, use audience
   `api://AzureADTokenExchange`, and give the credential a unique name such as
   `ado-cgfs-demo`. Save it.
8. Return to the draft ADO connection, select **Finish setup > Verify and save**,
   and authorize only the trusted deployment pipelines to use it.

Do not construct ADO's issuer or subject from a copied example. New eligible
Azure public-cloud connections use a Microsoft Entra issuer; older connections
can have `https://vstoken.dev.azure.com/<organization-id>` and a subject such as
`sc://<organization>/<project>/<service-connection-name>`. Always use the values
shown by your connection. If an existing connection is flagged as using a
deprecated issuer, follow ADO's **Update** conversion flow.

### 5) Add a separate GitHub federated credential

1. In the GitHub repository, open **Settings > Environments > New environment**
   and create `demo`. Restrict deployment branches and configure required
   reviewers as appropriate.
2. In the deployment app registration's **Certificates & secrets > Federated
   credentials**, select **Add credential > GitHub Actions deploying Azure
   resources**.
3. Enter the actual GitHub organization/owner and repository name. Select entity
   type **Environment** and enter `demo`, matching the workflows' `environment:`
   value.
4. Verify these values, give the credential a unique name such as
   `github-cgfs-demo`, and save:

   | Field | Value |
   |---|---|
   | Issuer | `https://token.actions.githubusercontent.com` |
   | Subject | `repo:<owner>/<repository>:environment:demo` |
   | Audience | `api://AzureADTokenExchange` |

Use the exact owner/repository/environment spelling and case. A branch-based
credential does not match these environment-based deployment jobs. Create an
additional credential for each additional environment or repository. ADO's
credential cannot authenticate GitHub, even when both use the same app.

The workflows already request `id-token: write` for deployment and authenticate
with `azure/login@v2`; no password or `AZURE_CLIENT_SECRET` needs to be added.

### 6) Update the environment variables files

Use the values for your own subscription and identity, not the checked-in demo
values. Keep the two files aligned on deployment target and role names; they
have different YAML schemas and variable names.

**ADO:** Update [`.ado/Environment/demo-variables.yml`](.ado/Environment/demo-variables.yml):

| Variable | Set to |
|---|---|
| `azureServiceConnection` | Exact ADO service connection **name** from step 4, not the client ID |
| `subscriptionId` | Add this variable with the target subscription ID; the infrastructure template-deployment task references it, but it is missing from the current demo file |
| `resourceGroupName`, `Location` | Target resource group name and Azure region |
| `foundryAccount`, `foundryProjectEndpoint` | Existing Foundry account name and project endpoint |
| `keyVaultSecretsUserRoleName`, `StorageBlobDataOwnerName`, `StorageQueueDataContributorName`, `StorageAccountContributorName` | Existing custom role names approved for the deployment |
| `CognitiveServicesUserName` | Role to grant the deployed managed identity on Foundry |
| `AgentPoolName`, `AgentVmImage` | Authorized agent pool and supported agent image |

For example, replace the existing service connection value and add
`subscriptionId` under the existing `variables:` list:

```yaml
variables:
  - name: azureServiceConnection
    value: "cgfs-demo-deployment"
  - name: subscriptionId
    value: "<subscription-id>"
```

Keep the other existing entries. ADO stores the tenant/client IDs in the service
connection; adding `AZURE_CLIENT_ID` or `AZURE_TENANT_ID` to this variables file
does not configure or change that connection.

**GitHub:** Update [`.github/Environments/demo-variables.yml`](.github/Environments/demo-variables.yml):

```yaml
env:
  AZURE_TENANT_ID: "<tenant-id>"
  AZURE_SUBSCRIPTION_ID: "<subscription-id>"
  AZURE_CLIENT_ID: "<application-client-id>"
```

Keep the existing `env:` mapping and other settings. Update `RESOURCE_GROUP`,
`AZURE_LOCATION`, `FOUNDRY_ACCOUNT`, `FOUNDRY_PROJECT_ENDPOINT`, and the
`*_ROLE_NAME` entries to match the corresponding ADO settings above. The
workflows parse this file and export it through `GITHUB_ENV`; GitHub does not
load it automatically. All values must be single-line strings.

These IDs are non-secret identifiers; never put client secrets, storage keys,
or deployment tokens in either file. Commit the configuration changes before
starting a new pipeline/workflow run. For full deployment sequencing, see the
[installation guide](docs/INSTALL.md).

References:
[ADO manual workload identity setup](https://learn.microsoft.com/en-us/azure/devops/pipelines/release/configure-workload-identity?view=azure-devops)
and [GitHub OIDC with Azure](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect).

### 7) Optionally build and deploy applications after infrastructure

Both infrastructure entry points expose a boolean `deployApplications` option,
disabled by default:

- **ADO:** Queue the [infrastructure pipeline](.ado/deploy-infrastructure.yml),
  choose `environmentName`, and enable **Build and deploy all three applications
  after infrastructure succeeds**.
- **GitHub:** Open **Actions > Deploy infrastructure > Run workflow**, choose
  the environment, and enable the same option.

When enabled, the Chat Function, Data Tool Function, and frontend build-and-deploy
jobs run in parallel only after the entire infrastructure job/stage succeeds.
They use the same source revision, environment settings, and deployment logic
as the standalone application pipelines/workflows. An infrastructure failure
or cancellation prevents all three from running; application failures fail the
overall run without rolling back infrastructure or other successful deployments.
Environment approvals and service-connection permissions still apply.

Leave the option disabled for infrastructure-only deployment. The standalone
application pipelines/workflows remain available for independent deployments.

## Quick Start

### 1) Prerequisites
- Python 3.11+
- Node.js 20+
- Azure Functions Core Tools v4
- Git

### 2) Frontend
```bash
cd frontend
npm install
npm run dev
```

Optional branding assets for the frontend can be set in `frontend/.env.local`:

```bash
VITE_ai-demo_LOGO_URL=https://<approved-ai-demo-logo-url>
VITE_STATE_SEAL_URL=https://<approved-state-seal-url>
VITE_HEADER_IMAGE_URL=https://<approved-header-photo-url>
```

### 3) Chat Function
```bash
cd functions/chat_api
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
func start
```

### 4) Data Tool Function
```bash
cd functions/data_tool_api
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
func start --port 7072
```

### 5) Environment
Copy `.env.example` values into service-specific local settings before running.

- Copy `functions/chat_api/local.settings.json.example` to `functions/chat_api/local.settings.json`
- Copy `functions/data_tool_api/local.settings.json.example` to `functions/data_tool_api/local.settings.json`

### 6) API Endpoints

#### chat_api (port 7071)
- `POST /api/chat` start async chat operation
- `GET /api/chat/operations/{operationId}` poll operation status
- `GET /api/chat/threads/{conversationId}` read thread history
- `POST /api/chat/attachments` proxy attachment upload to `data_tool_api`

#### data_tool_api (port 7072)
- `POST /api/voucher-search` primary tool endpoint for voucher/invoice retrieval
- `POST /api/voucher-get` exact lookup by `voucherId` or `invoiceNumber`
- `POST /api/invoice-search` backward-compatible alias for retrieval
- `POST /api/attachments` upload base64 attachments to Blob storage/local disk

For MVP Azure-hosted remote tool usage, endpoints are anonymous and can be called directly from the OpenAPI contract without credentials.

### MVP Behavior
- Frontend sends user message to `chat_api`.
- `chat_api` stores user message, creates async operation, and processes response in background.
- Default mode uses Foundry agent-native tool execution (`CHAT_TOOL_MODE=agent_native`), where the Foundry agent calls remote OpenAPI tools directly.
- Optional fallback mode (`CHAT_TOOL_MODE=server_orchestrated`) lets `chat_api` call `data_tool_api` directly before model response generation.
- `chat_api` supports Azure Foundry project agent references via `FOUNDRY_PROJECT_ENDPOINT`, `FOUNDRY_AGENT_NAME`, and `FOUNDRY_AGENT_VERSION`.
- `chat_api` can also call Azure Foundry Chat Completions when configured with deployment/API key settings.
- Frontend polls operation status until completion and renders assistant response.

## GitHub setup
```bash
git remote add origin <your-github-repo-url>
git branch -M main
git push -u origin main
```
