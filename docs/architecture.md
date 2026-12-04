# Architecture (MVP)

## Components
1. React frontend sends chat messages to `chat_api`.
2. `chat_api` writes user messages and async operation state to Cosmos DB (or in-memory fallback).
3. `chat_api` processes chat asynchronously and exposes a polling endpoint for operation status.
4. For invoice-oriented prompts, `chat_api` calls `data_tool_api` invoice search endpoint.
5. `data_tool_api` reads invoice data from Azure Blob (or local sample data fallback).
6. Attachments are uploaded through `chat_api` to `data_tool_api`, then stored in Blob/local storage.
7. `chat_api` uses Azure Foundry Chat Completions when configured.

## Notes
- Authentication is intentionally disabled for dev-only MVP.
- Infrastructure as code is deferred; resources can be provisioned manually first.
- Current implementation is HTTP-based tool orchestration for MVP simplicity.
- Future production hardening: Durable Functions/queue-based async execution, auth, and signed blob access.
