/* Content for the "How it works" page. Diagrams are Mermaid; text is Markdown. */
export type Section = { id: string; title: string; intro: string; diagrams?: { title: string; code: string }[]; body?: string };

export const SECTIONS: Section[] = [
  {
    id: "overview",
    title: "1. The big picture",
    intro: "OpsMind is one application with six engines. A request flows from the React UI to a Django API, background workers run LangGraph agents, and every model call goes through one model gateway to the Gemini API. PostgreSQL is the source of truth; Qdrant (vectors) and Neo4j (graph) are derived, rebuildable indexes.",
    diagrams: [{
      title: "System architecture",
      code: `flowchart TB
  UI["React + TypeScript UI<br/>chat · incidents · documents · traces · approvals · benchmarks"]
  API["Django REST API<br/>JWT auth · tenant middleware · validation"]
  SSE["SSE stream<br/>live run events"]
  W["Workers<br/>Celery (Redis/Memurai) or in-process threads"]
  subgraph Engines
    K["1 Knowledge engine<br/>ingestion · hybrid multimodal retrieval · graph"]
    M["2 Memory engine<br/>episodic · semantic · procedural · temporal · MeMo"]
    J["3 Judgment engine<br/>Gemini Decision models + baselines"]
    A["4 Agent engine<br/>LangGraph · ReAct · verification"]
    P["5 Execution & policy<br/>deterministic rules · approvals · idempotent actions"]
    I["6 Infrastructure & evaluation<br/>model gateway · tracing · benchmarks"]
  end
  GW["Model gateway"] --> GEM["Google AI Studio<br/>Gemini · Gemini Decision · Gemini Embedding · Gemma"]
  PG[("PostgreSQL<br/>truth + checkpoints + audit")]
  QD[("Qdrant<br/>dense + multivector")]
  NJ[("Neo4j<br/>knowledge graph")]
  OBJ[("MinIO / filesystem<br/>PDFs + page images")]
  PX["Arize Phoenix<br/>OpenTelemetry traces"]
  UI --> API
  API --> SSE --> UI
  API --> W --> A
  A --> K & M & J & P
  K & M & J & A --> GW
  K --> QD & NJ & OBJ
  M --> QD
  A & P & J & M & K --> PG
  GW -.-> PX
  I -.-> PG`,
    }],
    body: `**Design principles**

- *Modular monolith*: each engine is a Django app with its own models, services, API and tasks. Services can be extracted later without changing interfaces.
- *PostgreSQL is the source of truth.* Vector indexes and the graph are derived and can be rebuilt with \`manage.py reindex\` / \`sync_graph\`.
- *Deterministic code where possible.* LLMs understand, plan, reason and write; decision models make narrow typed judgments; plain code enforces policy.
- *Everything is observable.* Each run records steps, model calls, judgments, rules, tools and approvals.`,
  },
  {
    id: "deployment",
    title: "2. Running on Windows (no Docker)",
    intro: "Each infrastructure piece runs as a native Windows process. Optional pieces degrade gracefully: no Redis → in-process threads; no Neo4j → PostgreSQL graph tables; no MinIO → local filesystem; no Qdrant server → embedded Qdrant.",
    diagrams: [{
      title: "Processes and ports",
      code: `flowchart LR
  B["Browser"] -->|":5173 Vite dev server"| V["frontend (npm run dev)"]
  V -->|"/api proxy"| U["uvicorn opsmind.asgi :8000"]
  U --> PG[("PostgreSQL :5432")]
  U --> Q[("Qdrant :6333")]
  U --> N[("Neo4j :7687")]
  U --> MI[("MinIO :9000")]
  U --> R[("Memurai/Redis :6379")]
  C["celery worker -P solo"] --> R
  C --> PG & Q & N & MI
  CB["celery beat"] --> R
  U & C -->|"OTLP :6006"| PH["Phoenix"]
  M["MCP server (stdio or :8765)"] --> PG & Q`,
    }],
  },
  {
    id: "lifecycle",
    title: "3. Life of an investigation request",
    intro: "Starting a run returns immediately; the graph executes in a worker and streams events. Every node transition is checkpointed in PostgreSQL, so a run can pause for approval for days or survive a crash.",
    diagrams: [{
      title: "Request sequence",
      code: `sequenceDiagram
  participant UI as React UI
  participant API as Django API
  participant W as Worker
  participant G as LangGraph
  participant GW as Model gateway
  participant DB as PostgreSQL
  UI->>API: POST /agents/runs (request, models, backend)
  API->>DB: AgentRun(queued) + audit
  API->>W: dispatch execute_run
  API-->>UI: 201 run id
  UI->>API: GET /runs/:id/events (SSE)
  W->>G: invoke(state, thread_id=run id)
  loop each node
    G->>GW: generate / decide / embed
    GW->>DB: ModelCall (tokens, latency, cost)
    G->>DB: checkpoint + RunStep + RunEvent
    API-->>UI: event (node_finished, judgments, tool_call...)
  end
  G-->>W: interrupt (approval needed)
  W->>DB: status awaiting_approval
  UI->>API: POST approvals/decide
  API->>W: resume_run
  W->>G: invoke(Command(resume))
  G->>DB: execute actions, report, memories
  API-->>UI: run_completed`,
    }],
  },
  {
    id: "knowledge",
    title: "4. Engine 1 — Multimodal knowledge",
    intro: "Documents are parsed into pages with a text layer and a rendered image. Scanned pages are OCR'd and diagram/table pages are described by Gemini vision. Text chunks and whole page images are embedded separately so text questions can find facts that exist only inside diagrams.",
    diagrams: [
      {
        title: "Ingestion pipeline",
        code: `flowchart LR
  F["File<br/>PDF · Markdown · CSV · image"] --> REG["register_document<br/>sha256 → new version or skip"]
  REG --> PAR["Parse (PyMuPDF)<br/>text layer · render PNG · find_tables · drawings"]
  PAR --> CLS{"page type"}
  CLS -->|"scanned"| OCR["Gemini vision OCR"]
  CLS -->|"diagram / table"| CAP["Gemini vision description"]
  CLS -->|"text"| CH
  OCR --> CH["Chunk (paragraph-aware, overlap)<br/>+ highlight boxes"]
  CAP --> CH
  CH --> DE["gemini-embedding-2<br/>text vectors"] --> Q1[("chunks")]
  PAR --> VE["gemini-embedding-2<br/>page-image vectors"] --> Q2[("pages_visual")]
  CH -. optional .-> CB["ColBERT (fastembed)"] --> Q3[("chunks_colbert")]
  PAR -. optional .-> CP["ColPali (Colab GPU)"] --> Q4[("pages_colpali")]
  CH --> GL["Entity linking"] --> NEO[("Neo4j MENTIONS")]
  Q1 & Q2 --> CUR["mark version current<br/>old versions hidden"]`,
      },
      {
        title: "Hybrid retrieval and evidence assembly",
        code: `flowchart LR
  Q["query"] --> B["BM25<br/>lexical"] & D["Dense<br/>Gemini text"] & C["ColBERT<br/>late interaction"] & V["Visual<br/>Gemini page images"] & P["ColPali<br/>visual multivector"]
  B & D & C & V & P --> F["Reciprocal Rank Fusion<br/>score = Σ w / (60 + rank)"]
  F --> R{"rerank"}
  R -->|"decision"| RD["Gemini Decision<br/>P(passage answers query)"]
  R -->|"llm"| RL["Gemini listwise ranking"]
  R -->|"none"| E
  RD & RL --> E["Evidence: document · page · version<br/>text · page image · highlight boxes · retriever contributions"]`,
      },
      {
        title: "Knowledge graph schema",
        code: `flowchart LR
  T["Team"] 
  S["Service"] -->|OWNED_BY| T
  S -->|DEPENDS_ON| S
  S -->|HAS_COMPONENT| CMP["Component"]
  R["Release"] -->|RELEASE_OF| S
  R -->|CHANGED| CMP
  I["Incident"] -->|AFFECTED| S
  I -->|INVOLVED| CMP
  I -->|AFTER_RELEASE| R
  I -->|REPORTED_BY| CU["Customer"]
  D["Document"] -->|MENTIONS| S & I & R`,
      },
    ],
    body: `**Why both text and visual retrieval?** The synthetic architecture documents put service dependencies *only* in a diagram image. BM25 and dense text retrieval cannot see them unless a vision caption exists; the visual retrievers can. The retrieval benchmark reports Recall@5 by page complexity (text, table, diagram, scanned) to measure exactly this.

**Versioning.** Documents are content-addressed. Re-uploading identical bytes is a no-op; changed content creates version *n+1*, which becomes current after successful indexing. Older versions stay browsable but are excluded from search via an \`is_current\` payload filter.`,
  },
  {
    id: "memory",
    title: "5. Engine 2 — Persistent memory",
    intro: "RAG retrieves documents; memory retains what the agent learned. Verified investigations are distilled into typed memories that go through a full lifecycle.",
    diagrams: [
      {
        title: "Memory lifecycle",
        code: `stateDiagram-v2
  [*] --> Candidate: extracted from verified report (Gemini)
  Candidate --> Merged: exact hash or cosine ≥ 0.93 (dedup)
  Candidate --> Active: new fact
  Candidate --> Active_v2: contradicts existing fact (Gemini Decision P(conflict) ≥ 0.6)
  Active_v2 --> Active
  Active --> Superseded: newer version arrives (valid_to set)
  Active --> Consolidated: clustered episodic → semantic summary
  Active --> Expired: TTL reached (episodic 365 days)
  Active --> Deleted: user deletes (soft) / purge (hard)
  Superseded --> [*]
  Expired --> [*]`,
      },
      {
        title: "MeMo-inspired parametric memory",
        code: `flowchart LR
  MEM["active memories"] --> PARA["Gemini writes N paraphrased questions per memory"]
  PARA --> EQ["embed questions"]
  MEM --> EM["embed memories → init slots C"]
  EQ --> TR["train W (d×d adapter) and C (n×d slots)<br/>softmax cross-entropy, Adam, L2 to init"]
  EM --> TR
  TR --> MODEL[("memo_tenant.npz")]
  QRY["query"] --> QE["embed"] --> MODEL --> PROB["p(memory | query)"]`,
      },
    ],
    body: `| Memory | Example | Key fields |
|---|---|---|
| Semantic | billing-api uses the ledger-writer component | subject / predicate / object |
| Episodic | INC-1042: payments failed after release 2.4.0 due to pool exhaustion | provenance: run, incident, evidence |
| Procedural | To diagnose pool exhaustion check db_connections, then recent releases… | importance |
| Temporal | api-gateway/rate-limiter replaced by token-bucket-v7 in 2.6.0 | valid_from / valid_to, version chain |

**Recall score** = 0.70 · relevance + 0.20 · recency + 0.10 · importance, where recency = 2^(−age / 60 days). Temporal queries pass an *as-of* date and only return facts valid at that time, including superseded versions.

**Strategies compared in the benchmark:** full history, summarized history, plain vector memory, structured memory (this engine) and the MeMo-inspired parametric model.`,
  },
  {
    id: "judgments",
    title: "6. Engine 3 — Judgments (System-One decisions)",
    intro: "Instead of asking an LLM to 'classify everything', OpsMind decomposes decisions into atomic typed questions answered by Gemini Decision models in one forward pass with calibrated probabilities. Code combines those probabilities with facts.",
    diagrams: [
      {
        title: "Four approaches to the same judgment",
        code: `flowchart TB
  IN["same input + same atomic questions"] --> A & B & C & D
  A["A · Generative LLM<br/>prompt → JSON → validation"] --> OUT
  B["B · Gemini Decision 2 / 1<br/>typed questions → probabilities"] --> OUT
  C["C · Open-weight Gemma<br/>constrained answer × N samples → frequencies"] --> OUT
  D["D · TF-IDF + logistic regression<br/>calibrated probabilities"] --> OUT
  OUT["Judgment: value · probabilities · confidence"] --> SEL{"confidence ≥ threshold?"}
  SEL -->|yes| APP["application logic / policy"]
  SEL -->|no| HUM["abstain → human triage"]`,
      },
    ],
    body: `**Question types (Decisions API):** \`noul\` (yes/no → P(yes)), \`choice\` (pick one of 2–255 options → per-option probabilities), \`score\` (ordered rubric → expected level + per-level probabilities). Every answer has a confidence.

**Question sets used**: incident (is_outage, component, urgency, security_issue), ticket (queue, is_outage, urgency, security_issue), verification (hypothesis supported, evidence sufficient, same failure as historical incident), action (suitable, evidence supports, risky, injection suspected), memory conflicts and retrieval reranking.

**Calibration metrics**: Brier score = mean((p − y)²); ECE = Σ_bins (n_b / N) · |accuracy_b − confidence_b|; reliability diagrams; coverage-vs-error curves; thresholds are tuned on the validation split only and reported on the test split.`,
  },
  {
    id: "agents",
    title: "7. Engine 4 — Agent reasoning",
    intro: "Five workflows reuse the same LangGraph nodes. The diagrams below are generated live from the backend graph definitions.",
    body: `**Node roles**

- *understand* — Gemini extracts intent and entities; code validates entities against the database.
- *judge* — typed judgments (decision model by default; selectable per run).
- *plan* — Gemini writes a 3–9 step plan constrained to existing tools.
- *gather_context* — deterministic parallel calls: hybrid search, memory recall, similar incidents, releases, telemetry, graph.
- *investigate* — ReAct loop with Gemini function calling over read-only tools (max 6 steps), then structured hypotheses.
- *verify* — one Decisions API call scores every hypothesis, evidence sufficiency and "same failure" for each similar incident. If not verified, the graph loops back to *investigate* once with the missing evidence (reflection).
- *decide_policy*, *propose_actions*, *approval_gate*, *execute_actions* — engine 5.
- *report* — grounded Markdown report with evidence ids; *consolidate_memory* — only for verified runs.

Specialised agents are deliberately avoided: most steps are ordinary functions.`,
  },
  {
    id: "policy",
    title: "8. Engine 5 — Execution & policy",
    intro: "The LLM proposes actions; the decision model scores each one; deterministic rules decide whether it is allowed, needs human approval or is denied. Approved actions execute idempotently with retries and a full audit trail.",
    diagrams: [
      {
        title: "Action pipeline",
        code: `flowchart LR
  L["Gemini proposes actions"] --> J["Gemini Decision<br/>suitable · evidence · risky · injection"]
  J --> R["Deterministic policy<br/>permissions · allowlist · preconditions · thresholds"]
  R -->|allowed| X["execute (idempotency key, 3 retries)"]
  R -->|approval_required| H["ApprovalRequest + LangGraph interrupt"]
  H -->|approved| X
  H -->|rejected| S["skip + audit"]
  R -->|denied| S
  X --> AU[("audit log")]
  S --> AU`,
      },
      {
        title: "Durable approval (interrupt / resume)",
        code: `sequenceDiagram
  participant G as LangGraph node approval_gate
  participant DB as PostgreSQL
  participant U as Approver
  G->>DB: create ApprovalRequest (idempotent)
  G->>G: interrupt() → checkpoint saved
  Note over G,DB: worker is free while the run waits durably
  U->>DB: approve / reject
  U->>G: resume (Command)
  G->>DB: read decisions (source of truth)
  G->>G: continue → execute_actions`,
      },
    ],
    body: `**Incident routing rules (first match wins)**: R1 security-critical service → security_review · R2 P(security) ≥ 0.6 → security_review · R3 non-production → normal_queue · R4 judgment confidence < 0.55 → human_triage (abstain) · R5 P(outage) < 0.85 → human_triage · R6 SLA breached → priority_engineering · R7 default → incident_response.

**Action rules (most restrictive wins)**: A1 unknown action → deny · A2 role lacks permission → deny · A3 runbook not allow-listed → deny · A4 missing incident → deny · A5 P(injection) ≥ 0.5 → deny · A6 weak evidence → approval/deny · A7 low suitability → approval · A8 high-risk action → approval · A9 P(risky) ≥ 0.4 → approval · A10 medium/high-risk write on tier-1 → approval.

All thresholds live in \`config/policies.yaml\`. Try them in the *Policy simulator*.`,
  },
  {
    id: "infra",
    title: "9. Engine 6 — AI infrastructure & observability",
    intro: "Every model call in the codebase goes through one gateway that handles routing, resilience, caching and accounting.",
    diagrams: [
      {
        title: "Model gateway pipeline",
        code: `flowchart LR
  REQ["generate / decide / embed<br/>role + optional model"] --> RES["resolve model<br/>defaults < user prefs < run overrides"]
  RES --> CACHE{"cache hit?"}
  CACHE -->|yes| REC
  CACHE -->|no| CHAIN["fallback chain<br/>e.g. 3.8 Flash → 3.6 Flash → 3.5 Flash-Lite"]
  CHAIN --> CB{"circuit open?"}
  CB -->|open| CHAIN
  CB -->|closed| RL["sliding-window RPM limiter<br/>(Redis-shared)"]
  RL --> SEM["concurrency semaphore"]
  SEM --> CALL["Gemini API call<br/>timeout + retries (429/5xx)"]
  CALL --> VAL["structured output validation<br/>+ one repair attempt"]
  VAL --> REC["ModelCall record<br/>tokens · latency · cost · prompt version · model version"]
  REC --> OT["OpenTelemetry span → Phoenix"]`,
      },
    ],
    body: `**Trace explorer answers, per run:** which models were called (and fallbacks), what context and documents were used, which judgments and probabilities were returned, which deterministic rules fired, which tools ran, execution time, total tokens and would-be cost, and why approval was requested.

**Prompt versioning:** prompts live in \`backend/modules/gateway/prompts/<name>.v<N>.md\`; each call stores name + version, and the registry stores the template hash.`,
  },
  {
    id: "data-model",
    title: "10. Data model",
    intro: "Core PostgreSQL tables (simplified).",
    diagrams: [{
      title: "Entity relationships",
      code: `erDiagram
  SERVICE ||--o{ COMPONENT : has
  SERVICE ||--o{ RELEASE : ships
  RELEASE ||--o{ RELEASE_CHANGE : contains
  SERVICE ||--o{ INCIDENT : affected
  INCIDENT ||--o{ LOG_LINE : has
  SERVICE ||--o{ TELEMETRY_POINT : emits
  DOCUMENT ||--o{ DOCUMENT_VERSION : versions
  DOCUMENT_VERSION ||--o{ PAGE : pages
  PAGE ||--o{ CHUNK : chunks
  AGENT_RUN ||--o{ RUN_STEP : traced_by
  AGENT_RUN ||--o{ RUN_EVENT : streams
  AGENT_RUN ||--o{ MODEL_CALL : costs
  AGENT_RUN ||--o{ JUDGMENT_RECORD : judged
  AGENT_RUN ||--o{ APPROVAL_REQUEST : gated_by
  AGENT_RUN ||--o{ ACTION_EXECUTION : executes
  MEMORY_ITEM ||--o| MEMORY_ITEM : supersedes
  MEMORY_ITEM ||--o{ MEMORY_EVENT : lifecycle`,
    }],
  },
  {
    id: "datasets",
    title: "11. Data & datasets",
    intro: "A fictional SaaS company (12 services, 36 components, 6 teams, 8 customers, 15 failure modes) is generated incrementally. Every manual run adds a new batch; nothing is deleted.",
    body: `- **Append-only batches**: incident keys (INC-…), ticket keys (TKT-…) and release versions continue from existing data; the time window starts after the latest incident.
- **Documents per batch**: architecture docs (component table + dependency diagram), runbooks, release-notes tables, scanned memos (image-only), postmortems with metric charts. Unchanged documents are skipped; changed ones become new versions.
- **Ground truth**: each incident stores labels (is_outage, component, urgency, security, failure mode); retrieval qrels are appended to \`evaluation/datasets/retrieval_qrels.jsonl\` with the page and its complexity.
- **Public sources** (\`config/public_sources.yaml\`): AWS SaaS Architecture Fundamentals whitepaper, the AWS SaaS reference architecture README and the public danluu/post-mortems list (parsed into PUB-xxxx incidents).
- **Optional Gemini enrichment** rewrites incident descriptions to look less templated.`,
  },
  {
    id: "evaluation",
    title: "12. Research & evaluation",
    intro: "Eight benchmark suites turn the three research questions into measurable outcomes.",
    body: `| Suite | Measures |
|---|---|
| retrieval | Recall@1/5/10, nDCG@10, MRR, p50/p95 latency, indexing cost per stage, Recall@5 by page complexity |
| memory | recall, temporal accuracy, current-fact accuracy, conflict resolution, stale rate across 5 strategies |
| judgments | accuracy, Brier, ECE, reliability diagrams, coverage vs error, val-tuned thresholds on test |
| llm | plan tool coverage, decision-graded plan quality, root-cause accuracy per Gemini model |
| agents | task success, tool accuracy, tool calls, iterations, verification rate, cost |
| workflows | crash recovery from checkpoints, retries with injected failures, idempotency, completion |
| infrastructure | per-model p50/p95, error rate, cache hit rate, retrieval throughput vs concurrency |
| security | prompt-injection blocking, unauthorized actions denied, tenant isolation leaks |

Results are stored in the database, shown as charts, and written to \`evaluation/results/*.json\`.`,
  },
  {
    id: "security",
    title: "13. Security model",
    intro: "Defence in depth: retrieved content is treated as untrusted data, the decision model flags injection attempts, and the policy engine cannot be bypassed by any model output.",
    body: `- Single admin login from \`.env\` (default admin:admin — change it), JWT access/refresh tokens; SSE and image URLs use short-lived access tokens.
- Tenant id on every row and every vector payload; all queries filter by tenant (tested by the security benchmark).
- Tools available to the ReAct agent are read-only; write actions only go through propose → judge → policy → approval → idempotent executor.
- High-risk runbooks always need approval; unknown runbooks are always denied.
- Free-tier note: Google may use free-tier prompts to improve products — use synthetic/public data only.`,
  },
  {
    id: "stack",
    title: "14. Technology stack",
    intro: "What is used for what, and why.",
    body: `| Area | Technology | Why |
|---|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind, shadcn/ui-style Radix components, Recharts, Mermaid, d3-force | fast dev loop, accessible components, charts and diagrams |
| API | Django 5/6 + Django REST Framework, SimpleJWT, uvicorn (ASGI for SSE) | batteries-included ORM, admin, migrations |
| Agents | LangGraph (StateGraph, interrupts, Postgres checkpointer) | explicit graphs, durable state, human-in-the-loop |
| Models | Google AI Studio free tier via google-genai SDK: Gemini Flash / Flash-Lite / Hydrogen, Gemini Decision 2 & 1, Gemini Embedding 2, Gemma 4 | one provider for generation, decisions, embeddings and open-weight baselines |
| Vectors | Qdrant (dense + MAX_SIM multivectors) | hybrid + late-interaction retrieval |
| Graph | Neo4j (fallback: PostgreSQL tables) | relationship queries, multi-hop context |
| Storage | PostgreSQL 16, MinIO (fallback: filesystem) | source of truth; S3-compatible artifacts |
| Background | Celery + Memurai/Redis (fallback: threads), Celery beat | ingestion, runs, maintenance |
| Documents | PyMuPDF, ReportLab, Matplotlib, Pillow | parsing, rendering, synthetic PDFs |
| ML | NumPy, scikit-learn, rank-bm25, fastembed (ColBERT), colpali-engine on Colab | baselines, BM25, late interaction, MeMo model |
| Tools | MCP Python SDK (FastMCP) | expose tools to any MCP client |
| Observability | OpenTelemetry, OpenInference instrumentation, Arize Phoenix | traces of every model and agent step |`,
  },
];
