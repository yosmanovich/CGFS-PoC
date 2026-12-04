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
For infrastructure without application builds or publishing, use
[`deploy-infrastructure.yml`](deploy-infrastructure.yml) and the
[infrastructure-only instructions](docs/INSTALL.md#infrastructure-only-pipeline).

## Repo Structure

- `frontend/` React + Vite client
- `functions/chat_api/` Python Azure Function for chat orchestration
- `functions/data_tool_api/` Python Azure Function for tool calls
- `shared/` shared contracts and helper modules
- `docs/` architecture and setup notes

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
