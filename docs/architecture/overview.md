# Architecture overview

```mermaid
flowchart TB
  subgraph Frontend
    UI[React + TS + shadcn/ui]
  end
  subgraph Backend["Django modular monolith (backend/)"]
    API[api/ auth, health, files, jobs]
    GWY[modules/gateway]
    OPS[modules/operations]
    KNW[modules/knowledge]
    MEM[modules/memory]
    JDG[modules/judgments]
    POL[modules/policies]
    WFL[modules/workflows]
    AGT[modules/agents]
    OBS[modules/observability]
    EVL[modules/evaluation]
  end
  UI --> API
  API --> AGT & KNW & MEM & JDG & POL & WFL & OBS & EVL & OPS
  AGT --> KNW & MEM & JDG & POL & WFL
  KNW & MEM & JDG & AGT --> GWY
  GWY --> Gemini[(Google AI Studio)]
```

## Module boundaries

| Module | Owns | Depends on |
|---|---|---|
| `core` | config, tenant context, storage, background dispatch, jobs | – |
| `gateway` | every model call: routing, fallback, rate limits, circuit breakers, cache, accounting, prompts | core |
| `operations` | services, components, releases, incidents, tickets, telemetry, logs, synthetic + public data | core, knowledge (registration) |
| `knowledge` | documents/versions/pages/chunks, ingestion, retrievers, fusion, reranking, graph, incident similarity | gateway |
| `memory` | memory items & events, lifecycle, recall, MeMo model, benchmark strategies | gateway, knowledge.vectorstore |
| `judgments` | question specs, 5 backends, selective prediction, records, datasets | gateway |
| `policies` | pure deterministic rules | – |
| `workflows` | approvals, idempotent action executor, audit, internal issues | operations |
| `agents` | LangGraph state/nodes/graphs, tools, runner, SSE, MCP server | everything above |
| `observability` | RunStep spans, OTel/Phoenix, trace API | gateway, judgments, workflows |
| `evaluation` | metrics, 8 suites, benchmark runs | all |

Rules: modules talk through service functions (never another module's views); models reference other modules
by string ids where coupling would be accidental (e.g. `run_id` CharFields), which keeps extraction possible.

## Derived data
PostgreSQL → (ingestion) → Qdrant collections `opsmind_chunks`, `opsmind_pages_visual`, `opsmind_chunks_colbert`,
`opsmind_pages_colpali`, `opsmind_incidents`, `opsmind_memories`; PostgreSQL → (`sync_graph`) → Neo4j `:Entity` nodes.
Rebuild with `manage.py reindex --drop` and `manage.py sync_graph --clear`.
