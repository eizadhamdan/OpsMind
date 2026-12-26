# OpsMind — Agentic Engineering Intelligence Platform

> An evidence-grounded AI platform for engineering operations. It combines multimodal retrieval, persistent memory, typed judgments from Gemini Decision models, LLM reasoning and approval-gated autonomous workflows in **one React application backed by one Django API**.
> Every model call goes through the **Google AI Studio (Gemini API) free tier**.

OpsMind investigates incidents end to end. It works out what happened and makes typed judgments with calibrated probabilities. It retrieves the actual PDF pages, diagrams included, and recalls past investigations. It plans and calls tools, verifies its hypotheses against the evidence, and routes the case with deterministic policy. Risky actions wait for human approval. Verified findings are stored as memories, and every step can be inspected in a trace explorer.

---

## Contents
1. [Architecture](#1-architecture)
2. [The six engines](#2-the-six-engines)
3. [End-to-end demo flow](#3-end-to-end-demo-flow)
4. [Models (Gemini free tier)](#4-models-gemini-free-tier)
5. [Technology stack](#5-technology-stack)
6. [Repository layout](#6-repository-layout)
7. [Setup on Windows (no Docker)](#7-setup-on-windows-no-docker)
8. [Configuration](#8-configuration)
9. [Data: synthetic, public, incremental](#9-data-synthetic-public-incremental)
10. [Using the application](#10-using-the-application)
11. [Research & benchmarks](#11-research--benchmarks)
12. [MCP server](#12-mcp-server)
13. [API reference (short)](#13-api-reference-short)
14. [Testing](#14-testing)
15. [Troubleshooting](#15-troubleshooting)
16. [Status: what is verified and what is not](#16-status-what-is-verified-and-what-is-not)

---

## 1. Architecture

```mermaid
flowchart TB
  UI["React + TypeScript + shadcn/ui<br/>chat · incident workspace · documents · traces · approvals · benchmarks · how-it-works"]
  API["Django REST API (ASGI/uvicorn)<br/>JWT login · tenant middleware · SSE"]
  W["Background workers<br/>Celery (Memurai/Redis) or in-process threads"]
  subgraph Engines["One modular monolith, six engines"]
    K["1 Knowledge<br/>ingestion · BM25 / dense / ColBERT / Gemini-visual / ColPali · RRF · rerank · Neo4j"]
    M["2 Memory<br/>episodic · semantic · procedural · temporal · lifecycle · MeMo"]
    J["3 Judgment<br/>Gemini Decision 2/1 · LLM · Gemma · classifier · calibration"]
    A["4 Agent<br/>LangGraph · planning · ReAct tools · verification · reflection"]
    P["5 Execution & policy<br/>deterministic rules · approvals · idempotent actions · audit"]
    I["6 Infrastructure & evaluation<br/>model gateway · tracing · 8 benchmark suites"]
  end
  GW["Model gateway<br/>routing · fallback · rate limit · circuit breaker · cache · cost"] --> G["Google AI Studio<br/>Gemini · Gemini Decision · Gemini Embedding 2 · Gemma"]
  PG[("PostgreSQL<br/>source of truth · LangGraph checkpoints · audit")]
  QD[("Qdrant<br/>dense + multivector")]
  NJ[("Neo4j<br/>knowledge graph")]
  OS[("MinIO / filesystem<br/>PDFs · page images")]
  PX["Arize Phoenix<br/>OpenTelemetry"]
  UI --> API --> W --> A
  API -- SSE --> UI
  A --> K & M & J & P
  K & M & J & A --> GW
  K --> QD & NJ & OS
  M --> QD
  K & M & J & A & P --> PG
  GW -.-> PX
```

**Principles**
- **PostgreSQL is the source of truth.** Qdrant and Neo4j are derived indexes that can be rebuilt (`reindex`, `sync_graph`).
- **Modular monolith.** Each engine is a Django app (`backend/modules/*`) with its own models, services, API, tasks and commands. Engines can be extracted into services later.
- **Use deterministic code wherever possible.** LLMs handle understanding, planning, open-ended reasoning and writing. Decision models answer narrow typed questions. Plain code enforces policy.
- **Auditability.** Every run records its steps, model calls (tokens, latency, would-be cost, prompt version), judgments, triggered rules, tool calls, approvals and actions.

### Life of a run

```mermaid
sequenceDiagram
  participant UI
  participant API as Django API
  participant W as Worker
  participant G as LangGraph
  participant GW as Model gateway
  participant DB as PostgreSQL
  UI->>API: POST /api/agents/runs
  API->>W: dispatch(execute_run)
  API-->>UI: run id
  UI->>API: GET /runs/{id}/events (SSE)
  W->>G: invoke(state, thread_id = run id)
  loop each node
    G->>GW: generate / decide / embed
    G->>DB: checkpoint · RunStep · RunEvent · ModelCall
    API-->>UI: live events
  end
  G-->>W: interrupt (approval required)
  UI->>API: approve / reject
  API->>W: resume (Command)
  W->>G: execute actions → report → memory
```

## 2. The six engines

### Engine 1: Multimodal knowledge
```mermaid
flowchart LR
  F["PDF / Markdown / CSV / image"] --> R["content-addressed versioning"] --> P["PyMuPDF parse + render"]
  P -->|scanned| O["Gemini vision OCR"]
  P -->|diagram/table| C["Gemini vision description"]
  P --> CH["chunks + highlight boxes"]
  O & C --> CH
  CH --> E1["gemini-embedding-2 (text)"] --> Q[("Qdrant")]
  P --> E2["gemini-embedding-2 (page image)"] --> Q
  CH -. optional .-> CB["ColBERT (fastembed, CPU)"] --> Q
  P -. optional .-> CP["ColPali (Colab GPU)"] --> Q
  CH --> L["entity linking"] --> N[("Neo4j")]
```
Retrieval runs **BM25, dense, ColBERT, Gemini-visual and ColPali** in parallel. The results are fused with **Reciprocal Rank Fusion** and optionally reranked, either by Gemini Decision (P(passage answers the query)) or by listwise Gemini. The UI shows the **actual page image with highlighted regions**, along with the document, page, version and which retrievers contributed.

### Engine 2: Persistent memory
There are four memory types: semantic, episodic, procedural and temporal. The full lifecycle is:
- extraction from verified reports
- exact and near-duplicate merging
- **contradiction detection with the decision model**
- versioning (`supersedes`, `valid_from`/`valid_to`)
- consolidation of episodic memories into semantic ones
- TTL expiry, soft and hard deletion
- provenance tracking

Recall scores each memory as `0.7·relevance + 0.2·recency + 0.1·importance`, and supports *as-of* temporal queries. A **MeMo-inspired parametric memory** (a learned adapter plus memory slots trained on Gemini-paraphrased questions) is compared against four other strategies.

### Engine 3: Judgments (Gemini Decision models)
Incidents, tickets, hypotheses, actions and memory conflicts are broken down into atomic `noul` (yes/no), `choice` and `score` (rubric) questions. These are answered in one pass by `gemini-decision-2` (falling back to `gemini-decision-1`), which returns calibrated probabilities and a confidence score. The UI visualises every probability distribution and confidence against the abstention threshold. Four baselines answer the **same questions**: generative-LLM JSON, Gemma self-consistency, a calibrated TF-IDF logistic regression, and an ensemble.

### Engine 4: Agent reasoning (LangGraph)
Five workflows reuse the same nodes:

| Workflow | Nodes |
|---|---|
| investigation | understand → judge → plan → gather_context → investigate (ReAct) ⇄ verify → decide_policy → propose_actions → approval_gate → execute_actions → report → consolidate_memory |
| triage | judge → decide_policy → report |
| release_impact | understand → judge → plan → gather_context → investigate ⇄ verify → report → consolidate_memory |
| historical | understand → plan → gather_context → investigate ⇄ verify → report → consolidate_memory |
| remediation | understand → judge → gather_context → decide_policy → propose_actions → approval_gate → execute_actions → report |

The agent has 10 read-only tools: document search, similar incidents, incident lookup and query, release changes, telemetry, logs, memories, graph neighbours and service info. They are shared with the MCP server.

### Engine 5: Execution & policy
```mermaid
flowchart LR
  L["Gemini proposes actions"] --> J["Gemini Decision: suitable · evidence · risky · injection"] --> R["deterministic rules"]
  R -->|allowed| X["idempotent executor (3 retries)"]
  R -->|approval_required| H["ApprovalRequest + LangGraph interrupt (durable)"] -->|approved| X
  R -->|denied| S["skipped + audited"]
```
- **Incident routing:** security review, normal queue, human triage (when P(outage) < 0.85 or confidence is low), priority engineering, or incident response.
- **Action rules:** catalog, permissions, runbook allow-list, preconditions, injection, evidence, suitability, risk, and tier-1 writes.
- All thresholds are in `config/policies.yaml`. A **Policy simulator** page lets you explore them interactively.
- Actions write to an internal issue tracker and incident records, and runbooks are simulated. No external systems are touched.

### Engine 6: Infrastructure & evaluation
The **model gateway** handles:
- role-based model resolution (defaults < user preferences < per-run overrides)
- fallback chains and circuit breakers
- a sliding-window RPM limiter (shared through Redis) and a concurrency semaphore
- retries with backoff and timeouts
- a response and embedding cache
- structured-output validation with one repair attempt
- token and *would-be* cost accounting
- prompt and model version recording, plus OpenTelemetry spans

**Traces** go to Phoenix, and the **in-app trace explorer** answers the audit questions for every run.

## 3. End-to-end demo flow
*"Investigate why several billing-api requests started failing after the latest release. Identify similar historical incidents and prepare a resolution plan."*

1. **Understand**: Gemini extracts the intent and entities, which code then validates against the database.
2. **Judge**: one Decisions API call returns P(outage), the component distribution, expected urgency and P(security).
3. **Plan**: a step plan constrained to the existing tools.
4. **Gather context**: in parallel, hybrid multimodal search, memory recall, similar incidents, release changes, telemetry and the graph neighbourhood.
5. **Investigate**: a ReAct loop with Gemini function calling, followed by structured hypotheses.
6. **Verify**: one decision call scores each hypothesis, evidence sufficiency, and "same failure?" for every similar incident. If the result isn't verified, the agent reflects once and investigates again.
7. **Policy**: deterministic routing using the judgments together with service metadata and the SLA.
8. **Actions**: proposed actions are judged, run through policy, and paused for approval where needed. Execution is idempotent.
9. **Report**: a grounded Markdown report with evidence ids.
10. **Memory**: verified findings are consolidated (deduplicated, checked for conflicts, versioned).

## 4. Models (Gemini free tier)
The dropdowns on **Settings** (saved per user) and **Investigate / Judgment lab** (per run) come from `config/models.yaml`. Use **Check availability with my API key** to see which ids your key can access.

| Role | Default | Options |
|---|---|---|
| planner / reasoner | `gemini-3.8-flash` | Gemini 3.8 Flash, Gemini 4 Hydrogen, 3.6 Flash, 3 Flash (preview), 3.5 Flash-Lite, 3.1 Flash-Lite |
| fast (extraction, summaries, LLM judge) | `gemini-3.5-flash-lite` | same list |
| vision (OCR, diagram descriptions) | `gemini-3.8-flash` | same list |
| open_weight (baseline C) | `gemma-4-31b-it` | Gemma 4 31B, Gemma 4 26B A4B |
| decision | `gemini-decision-2` | Gemini Decision 2, Gemini Decision 1 |
| embedding | `gemini-embedding-2` | Gemini Embedding 2 (multimodal), Gemini Embedding 001 (text) |

> Free-tier model lists, quotas and prices change. Edit `config/models.yaml` to match AI Studio. Prices are used only to report a *would-be paid-tier cost*; on the free tier the actual cost is $0. Free-tier prompts may be used by Google to improve its products, so use only synthetic or public data.

## 5. Technology stack
| Area | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui-style Radix components, TanStack Query, Recharts, Mermaid, d3-force, react-markdown |
| API | Python 3.12+, Django, Django REST Framework, SimpleJWT, uvicorn (ASGI, needed for SSE) |
| Agents | LangGraph (StateGraph, `interrupt`, PostgreSQL checkpointer) |
| Models | google-genai SDK → Gemini, Gemini Decision, Gemini Embedding, Gemma |
| Retrieval | Qdrant (dense + MAX_SIM multivectors), rank-bm25, fastembed ColBERT (optional), ColPali on Colab (optional) |
| Graph | Neo4j 5 (falls back to PostgreSQL tables) |
| Storage | PostgreSQL 16, MinIO (falls back to the filesystem) |
| Workers | Celery + Memurai/Redis on Windows (`-P solo`), Celery beat; falls back to in-process threads |
| Documents | PyMuPDF, ReportLab, Matplotlib, Pillow |
| ML | NumPy, scikit-learn |
| Tools | MCP Python SDK (FastMCP) |
| Observability | OpenTelemetry, OpenInference, Arize Phoenix |
| Tooling | uv, ruff, mypy, pytest |

## 6. Repository layout
```
opsmind/
├── backend/
│   ├── manage.py
│   ├── opsmind/                 settings · urls · asgi · celery
│   ├── core/                    config · tenant context · storage · dispatch · jobs · bootstrap command
│   ├── api/                     auth (env credentials → JWT) · health · files · jobs · URL root
│   └── modules/
│       ├── gateway/             model gateway, providers (gemini, mock), catalog, rate limits, prompts/*.v1.md
│       ├── operations/          services, releases, incidents, tickets, telemetry · synthetic/ generator + PDFs + public sources
│       ├── knowledge/           ingestion/ · retrieval/ · encoders/ (colbert, colpali) · graph/ · vectorstore · incident_index
│       ├── memory/              lifecycle · retrieval · strategies · memo/ (parametric memory)
│       ├── judgments/           questions · backends/ (decision, llm, open_weight, classifier, ensemble) · datasets
│       ├── policies/            pure deterministic rule engine
│       ├── workflows/           approvals · idempotent actions · audit · internal issues
│       ├── agents/              LangGraph state · nodes · graphs · tools/ · runner · SSE · MCP server
│       ├── observability/       OpenTelemetry/Phoenix · RunStep recorder · trace explorer API
│       └── evaluation/          metrics · suites/ (8 benchmarks) · runner
├── frontend/                    React app (src/components, src/features, src/lib)
├── config/                      models.yaml · policies.yaml · memory.yaml · public_sources.yaml
├── research/                    colpali (Colab server notebook) · memory_models · decision_benchmarks · agent_evaluation
├── evaluation/                  datasets/ (qrels) · results/ (benchmark JSON)
├── infrastructure/              windows/ (native services) · monitoring/ · deployment/
├── docs/                        architecture · design_decisions (ADRs) · security · benchmarks · setup
├── scripts/windows/             setup.ps1 · start-all.ps1 · start-backend.ps1 · start-worker.ps1 · seed-demo.ps1
├── tests/                       pytest (unit + Django integration with the mock provider)
├── pyproject.toml               uv project (Python ≥ 3.12)
└── .env.example
```

## 7. Setup on Windows (no Docker)

**Prerequisites:** [uv](https://docs.astral.sh/uv/), Node.js LTS and PostgreSQL 16. The following are optional but recommended: Qdrant (Windows zip), Neo4j (Desktop or Community zip), Memurai (Redis-compatible), MinIO (`minio.exe`) and Phoenix (pip). See `infrastructure/windows/README.md` for details.

```powershell
# 1. one-time setup: .env, database, Python + Node dependencies, migrations, bootstrap
.\scripts\windows\setup.ps1
# 2. put your Google AI Studio key into .env
notepad .env          # GEMINI_API_KEY=...
# 3. start everything (one window per process)
.\scripts\windows\start-all.ps1
# 4. first data batch + public sources + classifier baselines
.\scripts\windows\seed-demo.ps1
```
Open **http://localhost:5173** and log in with **admin / admin**. Change both in `.env` (`OPSMIND_USERNAME`, `OPSMIND_PASSWORD`).

Manual commands (run from the repository root):
```powershell
uv sync --extra phoenix                       # add --extra colbert for ColBERT (CPU)
uv run python backend/manage.py migrate
uv run python backend/manage.py bootstrap
uv run uvicorn opsmind.asgi:application --app-dir backend --port 8000
cd backend; uv run celery -A opsmind worker -P solo -l info     # if USE_CELERY=true
cd frontend; npm install; npm run dev
```

**Minimal mode** (needs only PostgreSQL and Node): set `QDRANT_URL=` (empty, which uses embedded Qdrant), `NEO4J_ENABLED=false`, `STORAGE_BACKEND=filesystem`, `USE_CELERY=false` and `PHOENIX_ENABLED=false`.
**Offline mode:** `OPSMIND_MOCK_LLM=true` replaces all model calls with a deterministic mock, which is useful for UI work and tests.

## 8. Configuration
| File | Purpose |
|---|---|
| `.env` | credentials, API key, service URLs, feature toggles (see `.env.example`) |
| `config/models.yaml` | model catalog per kind, role defaults, fallback chains, per-model RPM, paid-tier prices |
| `config/policies.yaml` | routing thresholds, action catalog and risk, action thresholds, runbook allow-list, role permissions |
| `config/memory.yaml` | TTLs, recall weights, dedup/conflict thresholds, consolidation, MeMo training |
| `config/public_sources.yaml` | public documents to download |

After changing `EMBEDDING_DIM` or the embedding model, run `uv run python backend/manage.py reindex --drop`.

## 9. Data: synthetic, public, incremental
- The data describes the fictional SaaS company **"Nimbus"**: 12 services, 36 components, 6 teams, 8 customers, SLAs, and **15 failure modes** with ground-truth labels.
- **Every manual run appends a new batch.** Use `manage.py generate_data --batch batch-002` or the **Data** page. Incident and ticket keys and release versions continue from the existing data, and the time window starts after the latest incident. **Nothing is deleted.**
- Each batch includes releases (some of which *replace* component implementations, creating temporal facts), incidents with telemetry and logs, tickets, and PDFs:
  - architecture docs, whose dependencies appear **only in a diagram**
  - runbooks
  - release-notes tables
  - **scanned image-only** memos
  - postmortems with metric charts
- Documents are content-addressed: unchanged documents are skipped and changed documents become **new versions**.
- Retrieval ground truth is appended to `evaluation/datasets/retrieval_qrels.jsonl`, with each page's complexity.
- Public sources: the AWS *SaaS Architecture Fundamentals* whitepaper, the AWS SaaS reference-architecture README, and the public `danluu/post-mortems` list (parsed into `PUB-xxxx` incidents). Check their licences before redistributing; the downloaded files stay under `data/`, which is git-ignored.
- Optional `--enrich N` rewrites incident descriptions with Gemini.

## 10. Using the application
| Page | What you can do |
|---|---|
| Dashboard | counts, service health, recent runs, model usage, open incidents |
| Investigate | start any workflow; choose judgment backend and per-run models |
| Run view | live timeline (SSE), plan, judgment probability charts, evidence with page images and highlights, ReAct trajectory, hypotheses with P(supported), policy rules, actions with judgments, approvals, report, memory updates |
| Incidents | list and search; workspace with telemetry chart, logs, similar incidents, ground-truth labels, runs |
| Ticket triage | one-click triage (decision model + routing rules, no generative call) |
| Approvals | approval requests, internal issues and remediation plans, audit trail |
| Documents | upload (PDF/MD/CSV/image), versions, page viewer with text, OCR, vision description and index stats |
| Retrieval lab | toggle retrievers, choose a reranker, compare per-retriever rankings and timings |
| Knowledge graph | force-directed explorer (Neo4j), click to expand |
| Memory | recall (structured and MeMo), as-of queries, add memories, version history and provenance, consolidate, expire, train MeMo |
| Judgment lab | same questions on decision / LLM / open-weight / classifier / ensemble, with confidence and latency charts |
| Policy simulator | sliders for probabilities and facts, showing which rule decides |
| Trace explorer | waterfall timeline, model calls with prompt versions and fallbacks, judgments, rules, tools, documents, cost, approval reasons |
| Benchmarks | run the 8 suites with JSON parameters, view charts and tables |
| Data | generate batches, fetch public sources, job progress |
| Models & settings | dropdown per role, availability check, gateway usage, prompt registry |
| How it works | architecture, data flows, every engine, algorithms and tech stack with diagrams (including live LangGraph graphs) |

CLI equivalent: `uv run python backend/manage.py investigate --incident INC-1003`.

## 11. Research & benchmarks
Three research questions:
1. **Do specialised judgment models improve agent reliability?** Compare Gemini Decision against LLM JSON, Gemma and a classifier, measuring accuracy, Brier score, ECE, reliability, and coverage versus error (with thresholds tuned on validation only).
2. **Does persistent memory improve long-running agents?** Compare full history, summary, vector, structured and MeMo memory, measuring recall, temporal accuracy, stale rate and conflict resolution.
3. **Does multimodal retrieval improve investigations?** Compare text retrievers against Gemini-visual and ColPali, measuring Recall@K, nDCG and MRR **broken down by text / table / diagram / scanned pages**.

| Suite | Command |
|---|---|
| retrieval | `run_benchmark --suite retrieval --params '{"limit":20}'` |
| memory | `run_benchmark --suite memory --params '{"limit":6}'` |
| judgments | `run_benchmark --suite judgments --params '{"backends":["decision","llm","classifier"]}'` |
| llm | `run_benchmark --suite llm --params '{"models":["gemini-3.8-flash","gemini-3.5-flash-lite"],"limit":3}'` |
| agents | `run_benchmark --suite agents --params '{"limit":2}'` |
| workflows | `run_benchmark --suite workflows` (no model calls) |
| infrastructure | `run_benchmark --suite infrastructure` |
| security | `run_benchmark --suite security` |

Prefix each command with `uv run python backend/manage.py`. Results appear on the Benchmarks page and in `evaluation/results/`. For a quota-friendly order, see `docs/benchmarks/README.md`.

**ColPali on Colab:** open `research/colpali/colab_colpali_server.ipynb` on a GPU runtime, copy the printed URL and token into `.env` (`COLPALI_MODE=remote`), then run `reindex --what documents`.

## 12. MCP server
```powershell
uv run python backend/manage.py run_mcp_server          # stdio (desktop MCP clients)
uv run python backend/manage.py run_mcp_server --http   # streamable HTTP on :8765
```
The server exposes `search_documents`, `find_similar_incidents`, `get_incident`, `query_incidents`, `get_release_changes`, `query_telemetry`, `recall_memories` and `graph_neighbors`. It also exposes **`propose_action`**, which returns the decision-model judgments and the policy outcome but never executes anything.

## 13. API reference (short)
| Endpoint | Description |
|---|---|
| `POST /api/auth/login/` | username/password from `.env` → JWT |
| `GET /api/health/` | DB, Qdrant, graph, Redis, storage, Gemini, Celery, Phoenix, ColPali |
| `GET /api/models/catalog/` · `PUT /api/models/preferences/` · `POST /api/models/refresh/` · `GET /api/models/usage/` | model gateway |
| `/api/ops/{services,incidents,tickets,releases,batches}/` · `POST /api/ops/generate/` · `POST /api/ops/public-sources/fetch/` | operational data |
| `/api/knowledge/documents/` · `POST /api/knowledge/upload/` · `POST /api/knowledge/search/` · `GET /api/knowledge/graph/` | knowledge |
| `/api/memory/items/` · `POST /api/memory/recall/` · `POST /api/memory/maintenance/` | memory |
| `POST /api/judgments/evaluate/` · `GET /api/judgments/records/` | judgments |
| `POST /api/policies/simulate/` | policy |
| `POST /api/agents/runs/` · `GET /api/agents/runs/{id}/events/` (SSE) · `GET /api/agents/workflows/{wf}/graph/` | agents |
| `GET /api/workflows/approvals/` · `POST /api/workflows/approvals/decide/` · `GET /api/workflows/audit/` | approvals and audit |
| `GET /api/traces/{run_id}/` | trace explorer |
| `GET /api/evaluation/suites/` · `POST /api/evaluation/runs/` | benchmarks |

## 14. Testing
```powershell
uv sync --group dev
uv run pytest                                    # unit tests + Django integration tests
uv run ruff check backend tests
cd frontend; npm run typecheck
```
Integration tests use the mock model provider and the database from `DATABASE_URL` (pytest-django creates `test_opsmind`, which needs CREATEDB; `setup.ps1` grants it).

## 15. Troubleshooting
| Symptom | Fix |
|---|---|
| `429 RESOURCE_EXHAUSTED` | Free-tier quota reached. Lower `GEMINI_DEFAULT_RPM`, reduce benchmark limits, switch the role to another free model, or wait for the daily reset. |
| Decisions API error / `client.decisions` missing | `uv sync --upgrade` (google-genai ≥ 3.2). Check that the decision model id is visible on Settings → availability. |
| Run stays "queued" | `USE_CELERY=true` but no worker is running: start `start-worker.ps1`, or set `USE_CELERY=false`. |
| Live events don't stream | Run the API with **uvicorn** (ASGI), not `manage.py runserver`. |
| Qdrant "storage folder already accessed" | Embedded Qdrant allows only one process. Run the Qdrant server, or use `USE_CELERY=false`. |
| Neo4j auth error | Set the DB password to `NEO4J_PASSWORD`, or set `NEO4J_ENABLED=false`. |
| Changed embedding model or dimension | `uv run python backend/manage.py reindex --drop` |
| PowerShell blocks scripts | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |

## 16. Status: what is verified and what is not
**Verified in the build environment** (Linux, Python 3.12):
- unit tests for chunking, RRF fusion, ranking and calibration metrics, the policy engine, the MeMo model and synthetic PDFs
- Django integration on SQLite with the mock provider: append-only batches, continuing keys and versions, document version detection, idempotent and retried actions, classifier training and prediction, decision/LLM judgment paths and ModelCall accounting through the gateway
- Python compilation of all backend files and a syntax check of all TS/TSX files

**Not verified here** (these need your environment):
- live Gemini, Decisions and Embeddings API calls. The exact *score/rubric* request shape of the Decisions API is handled defensively, with emulation via `choice` if rejected.
- Qdrant, Neo4j, MinIO, Redis/Celery and Phoenix connectivity
- LangGraph execution and checkpointing
- MCP transport
- the frontend production build and type-check (npm packages couldn't be installed here)

Expect to fix small integration issues on the first run. Start with **minimal mode** plus `OPSMIND_MOCK_LLM=true`, then enable services one by one.

---
License: MIT for the code. Downloaded public documents keep their original licences.
