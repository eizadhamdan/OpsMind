# OpsMind Backend

The OpsMind backend is a Django REST Framework API and modular monolith. It owns operational records, authentication, background work, agent runs, retrieval and memory APIs, policy decisions, model gateway access, and evaluation endpoints. PostgreSQL is the source of truth; vector, graph, and object-storage services support derived or binary data.

For the overall platform architecture and end-to-end workflows, see the [repository README](../README.md). For a complete local environment, see the [Windows setup guide](../scripts/windows/README.md) or [Linux setup guide](../scripts/linux/README.md).

## Requirements

- Python 3.12 or newer
- [`uv`](https://docs.astral.sh/uv/)
- PostgreSQL 16, with a database and user available to the configured connection string
- Node.js LTS if you are running the frontend locally

Depending on enabled features, the backend can also use Qdrant, Neo4j, Redis/Memurai, MinIO, and Arize Phoenix. The root `.env.example` documents the settings. Optional retrieval extras include ColBERT and ColPali.

## Setup

Run commands from the repository root because `pyproject.toml`, `.env`, `config/`, `data/`, and `evaluation/` are rooted there.

```powershell
uv sync --group dev
Copy-Item .env.example .env
```

```bash
uv sync --group dev
cp .env.example .env
```

Edit `.env` before starting the service:

- Set `DATABASE_URL` to a reachable PostgreSQL database.
- Change the local demo credentials (`OPSMIND_USERNAME` and `OPSMIND_PASSWORD`) and set a secure `DJANGO_SECRET_KEY`.
- Set `GEMINI_API_KEY` for live model calls. Set `OPSMIND_MOCK_LLM=true` to exercise workflows without calling a model provider.
- If Redis/Memurai and a Celery worker are not available, set `USE_CELERY=false`; tasks then run on an in-process thread pool.
- For a minimal local setup, use filesystem storage, disable Neo4j and Phoenix, and use embedded Qdrant (or disable optional retrieval features as needed). The platform setup guides document the supported minimal-mode values.

Create or update the database schema:

```powershell
uv run python backend/manage.py migrate
```

For a complete initial setup—including service checks, frontend dependencies, migrations, and bootstrap data—prefer the [Windows](../scripts/windows/README.md) or [Linux](../scripts/linux/README.md) setup script.

## Run the API

Start the ASGI application from the repository root:

```powershell
uv run uvicorn opsmind.asgi:application --app-dir backend --host 127.0.0.1 --port 8000 --reload --reload-dir backend
```

```bash
uv run uvicorn opsmind.asgi:application --app-dir backend --host 127.0.0.1 --port 8000 --reload --reload-dir backend
```

The local API is served at `http://127.0.0.1:8000/api/`. Use uvicorn/ASGI when testing live run events; the frontend's Vite server proxies `/api` to this address by default.

To run the frontend alongside it, use a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

The default local login is `admin` / `admin`, unless overridden in `.env`. Change those values before exposing the service beyond a trusted local environment.

## Architecture

```text
backend/
  opsmind/       Django settings, root URLs, WSGI/ASGI entry points
  api/           Authentication, tenant middleware, health, files, jobs, API URLs
  core/          Typed environment config, shared models, task dispatch, storage, utilities
  modules/
    agents/          LangGraph workflows, runs, events, checkpoint integration
    evaluation/      Benchmark suites, result storage, background tasks
    gateway/         Model catalog, provider calls, preferences, usage, tracing
    judgments/       Typed judgments and evaluation backends
    knowledge/       Documents, ingestion, retrieval, vector and graph integrations
    memory/          Memory records, recall, consolidation, lifecycle
    observability/   Trace APIs and instrumentation
    operations/      Services, incidents, tickets, telemetry, data generation
    policies/        Deterministic action/routing policy
    workflows/       Approval requests, action execution, audit records
  samples/
    telemetry_charts/ Standalone chart-definition JSON exports for incident metrics
```

`backend/opsmind/urls.py` mounts the API at `/api/`; `backend/api/urls.py` includes the domain routes. Domain-specific behavior and models live in `backend/modules/<area>/`, while shared configuration and infrastructure helpers live in `backend/core/`.

The chart JSON files in `backend/samples/telemetry_charts/` are reference artifacts, not Django fixtures or runtime inputs.

### Persistence and background work

- PostgreSQL is canonical for tenant-scoped operational records, workflow state, and audit information.
- Qdrant stores derived dense and multivector indexes; Neo4j stores the knowledge graph. These indexes can be rebuilt from canonical records.
- Documents and rendered page artifacts use the configured storage backend (filesystem or MinIO).
- With `USE_CELERY=true`, task dispatch uses Celery and a Redis-compatible broker. Start a Celery worker (and beat where configured) along with the API. With `USE_CELERY=false`, dispatched jobs run in-process, suitable for a minimal local environment but not durable worker execution.
- Celery beat persists its schedule under the ignored root `data/` directory, not beside the backend source files.
- Tenant context is selected from the `X-Tenant` request header or `DEFAULT_TENANT`.

## Configuration

`backend/core/config.py` loads the root `.env` and exposes the typed settings used by the application. Keep credentials in `.env`; do not commit them.

| Setting group | Examples | Purpose |
|---|---|---|
| Django and auth | `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `OPSMIND_USERNAME`, `OPSMIND_PASSWORD` | Web security, allowed hosts, local login |
| Tenant and CORS | `DEFAULT_TENANT`, `CORS_ALLOWED_ORIGINS` | Request tenant context and browser origins |
| Model gateway | `GEMINI_API_KEY`, `OPSMIND_MOCK_LLM`, `GEMINI_DEFAULT_RPM`, `GEMINI_TIMEOUT_SECONDS` | Provider access and request limits |
| Database | `DATABASE_URL` | PostgreSQL connection |
| Retrieval | `QDRANT_URL`, `QDRANT_PATH`, `EMBEDDING_DIM`, `COLBERT_ENABLED`, `COLPALI_MODE` | Vector and multimodal retrieval |
| Graph | `NEO4J_ENABLED`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Knowledge graph configuration |
| Workers | `USE_CELERY`, `REDIS_URL` | Celery dispatch and broker |
| File storage | `STORAGE_BACKEND`, `FILESYSTEM_STORAGE_ROOT`, `MINIO_*` | Uploaded documents and artifacts |
| Observability | `PHOENIX_ENABLED`, `PHOENIX_COLLECTOR_ENDPOINT`, `PHOENIX_PROJECT` | OpenTelemetry export |

Catalogs and domain policy are configured in the root `config/` directory:

- `models.yaml` — model roles, defaults, and fallback chains
- `policies.yaml` — deterministic routing rules and action policy
- `memory.yaml` — memory lifecycle and retrieval settings
- `public_sources.yaml` — public data sources

After changing the embedding model or `EMBEDDING_DIM`, rebuild the derived indexes using the `reindex` management command (see below).

## Authentication and tenant context

`POST /api/auth/login/` accepts the configured `OPSMIND_USERNAME` and `OPSMIND_PASSWORD` and returns an access token and refresh token. Authenticated API requests use `Authorization: Bearer <access-token>`. `POST /api/auth/refresh/` exchanges a refresh token for a new access token.

The local setup uses a configured admin account rather than a public sign-up flow. The middleware resolves the request tenant from `X-Tenant` or `DEFAULT_TENANT`; domain views scope their records to that tenant.

## API overview

All endpoints are under `/api/`.

| Prefix | Main responsibility |
|---|---|
| `auth/`, `health/`, `jobs/`, `files/` | JWT login/refresh, dependency checks, background-job status, stored files |
| `ops/` | Services, incidents, telemetry, tickets, releases, operational datasets |
| `agents/` | Workflow catalog, run creation, run status/details, SSE event stream |
| `knowledge/` | Document upload/versioning, retrieval, similar incidents, graph |
| `memory/` | Memory records, recall, and lifecycle operations |
| `judgments/` | Judgment evaluation and stored results |
| `policies/` | Deterministic policy simulation |
| `workflows/` | Approval decisions, audit logs, action executions, internal issues |
| `models/` | Model catalog, user preferences, availability, usage, prompts |
| `traces/` | Run trace details |
| `evaluation/` | Benchmark suites, runs, and results |

Useful local checks:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health/
```

Use the JWT returned from login for endpoints that require authentication. Refer to the [root API overview](../README.md#12-api-reference-short) for representative endpoint paths.

## Management commands

Run Django management commands from the repository root using `uv run python backend/manage.py <command>`.

| Command | Purpose |
|---|---|
| `migrate` | Apply Django database migrations |
| `generate_data --batch <name>` | Append a synthetic operational data batch |
| `fetch_public_docs` | Fetch configured public documents |
| `ingest_documents` | Ingest registered documents |
| `reindex` | Rebuild configured retrieval indexes; use `--drop` when changing embedding dimensions/models |
| `sync_graph` | Synchronize graph data |
| `investigate --incident <key>` | Start an investigation from the CLI |
| `run_benchmark --suite <name>` | Execute a benchmark suite |
| `train_classifiers` | Train classifier-based judgment baselines |
| `memory_maintenance` | Run configured memory maintenance |
| `run_mcp_server` | Start the MCP server (`--http` enables its HTTP mode) |

Check `--help` for each command's arguments. Background task commands may require the worker/broker configuration described above.

## Tests and checks

The test configuration is defined in the root `pyproject.toml`; tests are in the root `tests/` directory. The test setup defaults to the mock model provider, filesystem storage, disabled Neo4j, disabled Celery, and disabled Phoenix.

```powershell
uv sync --group dev
uv run pytest
uv run ruff check backend tests
uv run python backend/manage.py check
```

Integration tests use the configured PostgreSQL connection and may need permission to create the test database. Set `OPSMIND_MOCK_LLM=true` when running without a model key.

## Troubleshooting

| Symptom | Likely cause or action |
|---|---|
| Database connection or migration failure | Confirm PostgreSQL is running, the database exists, and `DATABASE_URL` is correct |
| Run remains queued | If Celery is enabled, start the broker and worker; otherwise use `USE_CELERY=false` for local in-process dispatch |
| Run events do not stream | Start the API with uvicorn/ASGI and check the frontend's `/api` proxy |
| Qdrant local storage is locked | Embedded Qdrant should not be opened by multiple backend processes; use a Qdrant server or a single API process |
| Neo4j connection error | Verify the URI/credentials or disable Neo4j with `NEO4J_ENABLED=false` for supported minimal use |
| Model request fails | Check `GEMINI_API_KEY`, model availability, quota, and the gateway settings; use mock mode for local UI/tests |
| Changed embedding model or dimension | Run `uv run python backend/manage.py reindex --drop` |
| Stored file cannot be opened | Verify `STORAGE_BACKEND` and the configured filesystem path or MinIO bucket/credentials |
