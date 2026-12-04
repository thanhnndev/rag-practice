# AGENTS.md

EduRAG: Advanced RAG over Vietnamese education law. Local demo on Windows 11. Docs and UI are in Vietnamese.

## Commands

| Task | Command |
|---|---|
| First-time setup | `./run.ps1 setup` |
| Crawl (if needed) + re-ingest, drops data | `./run.ps1 ingest` |
| API, production mode, :27480 | `./run.ps1 api` |
| Web, build + start, :3000 | `./run.ps1 web` |
| Tests (hermetic, no real services) | `uv run pytest` |
| Parse corpus without embedding | `uv run python -m src.ingest.pipeline --dry-run` |
| Rebuild only the Neo4j graph | `uv run python -m src.ingest.pipeline --graph-only` |
| Golden set / retrieval eval / answer eval | `uv run python -m src.eval.golden_set` / `retrieval_eval` / `answer_eval` |

Services (Docker, bound to 127.0.0.1): Postgres 27438, Qdrant 27453, Neo4j 27474 (HTTP) / 27487 (bolt),
Redis 27479, Langfuse 27491.

## Layout

| Path | Content |
|---|---|
| `src/ingest/` | crawl (HuggingFace dataset), legal parser, ingestion pipeline |
| `src/services/legal_retrieval.py` | retrieval used by the chat tool |
| `src/agent/` | Pydantic AI agent, SSE streaming, `search_legal_knowledge` tool |
| `src/api/` | FastAPI routers |
| `src/core/` | config, auth, tracing, guardrails |
| `src/graphrag/`, `src/search/` | older retriever; still used by routing config and RAGAS experiments, not by chat retrieval |
| `src/eval/`, `evals/` | evaluation code; golden set and reports |
| `web/` | Next.js app (see `web/AGENTS.md` before changing it) |
| `docs/` | report, presentation script, FAQ, diagram |

## Rules

- Never print or commit `.env`. Add new settings to `.env.example` with a working local default.
- Tooling: `uv` for Python 3.12, `bun` for the web app. LF line endings.
- Embeddings are OpenAI, chat is DeepSeek (`deepseek-flash`, thinking disabled), rerank is a Cohere trial key
  with a tight rate limit: throttle anything that calls it in a loop.
- Legal structure is Document > Chapter > Section > Article (Điều) > Clause (Khoản) > Point (Điểm).
  Graph edges between documents point from the newer (acting) document to the older one.
- After changing the parser or chunking, re-ingest, then re-check the golden set and evals.
- Use `127.0.0.1` for local services: `localhost` stalls Postgres connections on Windows.
- Each chat request is one trace rooted at `chat` (`RequestTrace`); the background faithfulness check
  (`src/services/self_check.py`, `SELF_CHECK_ENABLED`) adds one LLM call per retrieved answer.
- Tracing goes to Langfuse; new pipeline steps should be wrapped with `observe` from `src/core/langfuse_tracing.py`.
