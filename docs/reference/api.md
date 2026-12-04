# Legal AI: API Specification

## 🔑 Authentication
Most endpoints require a valid JWT in the `Authorization: Bearer <token>` header.
API key access is also exposed through the auth endpoints and uses the same Bearer-style header in the current implementation.

## 💬 Chat Endpoints

### `POST /api/chat`
Standard synchronous chat completion.
- **Request Body**:
  ```json
  {
    "query": "Content of the legal inquiry",
    "session_id": "Optional UUID",
  }
  ```
- **Response**: `200 OK` with JSON content.

### `POST /api/chat/stream`
Server-Sent Events (SSE) streaming chat completion.
- **Request Body**: Same as above.
- **Response**: `text/event-stream`.

### `POST /chat` (Deprecated)
Backwards-compatible endpoint for legacy clients (no auth, rate-limited).
- **Request Body**:
  ```json
  { "query": "..." }
  ```
- **Response**: `200 OK` with JSON `{ "response": "..." }` and `X-Deprecated` header.

## 🔐 Auth Endpoints

### `POST /api/auth/register`
Register a new user.

### `GET /api/auth/verify-email`
Verify email using a `token` query parameter.

### `POST /api/auth/resend-verification`
Resend email verification for an unverified user (rate-limited + cooldown).

### `POST /api/auth/login`
Obtain a JWT access token.

### `GET /api/auth/me`
Get the current authenticated user.

### `GET /api/auth/profile`
Get the current user via API-key-based access.

### `POST /api/auth/api-keys`
Create a new API key for the current user.

### `GET /api/auth/api-keys`
List active API keys for the current user.

### `DELETE /api/auth/api-keys/{key_id}`
Deactivate an API key owned by the current user.

### `POST /api/auth/logout`
Revoke the current session (JWT cookie/session cleanup).

## 💬 Session Endpoints

### `POST /api/sessions`
Create a new conversation session.

### `GET /api/sessions`
List all conversation sessions for the authenticated user.

### `GET /api/sessions/{session_id}`
Retrieve a specific session and its message history.

### `GET /api/sessions/{session_id}/messages`
List messages in a session.

### `POST /api/sessions/{session_id}/messages`
Append a message to a session (user/assistant/tool messages).

### `PATCH /api/sessions/{session_id}/messages/{message_id}/feedback`
Update message feedback (like/dislike + optional text).

### `PATCH /api/sessions/{session_id}`
Update session metadata (e.g., title).

### `DELETE /api/sessions/{session_id}`
Delete a session.

## 👥 Admin Endpoints (Require `admin` role)

### `GET /api/admin/users`
List registered agents/users in the system.

### `POST /api/admin/users`
Create a new user (admin only).

### `PUT /api/admin/users/{user_id}`
Update user (role, active status).

### `GET /api/admin/users/{user_id}/sessions`
List sessions of a user (admin view).

### `GET /api/admin/sessions`
List all sessions (admin view).

### `GET /api/admin/sessions/{session_id}`
Get session detail with metadata.

### `GET /api/admin/sessions/{session_id}/messages`
List messages in a session (admin view).

### `GET /api/admin/keys`
List API keys (admin view).

### `POST /api/admin/keys`
Generate a new API key (admin).

### `DELETE /api/admin/keys/{key_id}`
Revoke an API key (admin).

### `GET /api/admin/metrics`
Fetch real-time performance metrics (CPU, Memory, RAG Latency).

### `GET /api/admin/metrics/enhanced`
Fetch enhanced metrics including dependency probes and pipeline stats.

### `GET /api/admin/feedback-stats`
Aggregate feedback stats across sessions/messages.

### `GET /api/admin/tracing`
Audit logs and request analytics for debugging and monitoring.

### `GET /api/admin/langfuse-traces`
List Langfuse traces (admin).

### `GET /api/admin/langfuse-traces/{trace_id}`
Get trace details (admin).

### `GET /api/admin/langfuse-traces/{trace_id}/observations`
List observations for a trace (admin).

### `GET /api/admin/langfuse-metrics`
Langfuse metrics aggregation (admin).

### `GET /api/admin/audit-logs`
Query audit logs with pagination + filters (admin).

### `GET /api/admin/feedback`
List feedback entries with pagination (admin).

### `GET /api/admin/logs`
System logs with filtering (admin).

### `GET /api/admin/pipeline`
Data pipeline status snapshot (admin).

### `GET /api/admin/evaluations`
List evaluation runs/datasets (admin).

### `GET /api/admin/evaluations/datasets`
List evaluation datasets (admin).

### `GET /api/admin/evaluations/datasets/{dataset_name}`
Get dataset details (admin).

### `DELETE /api/admin/evaluations/datasets/{dataset_name}`
Delete a dataset (admin).

### `DELETE /api/admin/evaluations/datasets/{dataset_name}/runs/{run_name}`
Delete an evaluation run (admin).

### `POST /api/admin/evaluations/run`
Run an evaluation (admin).

### `POST /api/admin/evaluations/run-ragas`
Run RAGAS evaluation (admin).

### `POST /api/admin/evaluations/generate-test-cases`
Generate golden test cases (admin).

### `GET /api/admin/evaluations/{experiment_id}`
Get experiment details (admin).

## 🧰 Tools

### `GET /api/tools`
List available agent tools and their JSON-schema parameters.

### `GET /api/tools/{name}/schema`
Get a single tool schema in OpenAI function-calling format.

## 🕸️ GraphRAG (Internal — Not Registered)

**⚠️ Các endpoints này được định nghĩa trong `src/api/graphrag_endpoint.py` nhưng CHƯA được đăng ký trong `main.py` (không có `app.include_router`). Hiện tại không accessible qua app.**

Defined in `src/api/graphrag_endpoint.py` but NOT registered in `main.py`.

### `POST /graphrag/search`
Run GraphRAG hybrid retrieval.

### `POST /graphrag/search-with-relationships`
Run retrieval including relationship expansion.

### `POST /graphrag/search-temporal`
Run temporal-aware retrieval.

### `POST /graphrag/amendment-chain`
Fetch amendment chain for a document/article.

### `POST /graphrag/legacy-search`
Run legacy vector-only retrieval.

### `GET /graphrag/health`
GraphRAG dependency health.

### `GET /graphrag/features`
GraphRAG feature flags and configuration.

## 🏥 Health Checks
- `GET /health`: Core system health (DB connection).
- `GET /ready`: System readiness (DB + Qdrant + LLM status).
- `GET /live`: Process status.
