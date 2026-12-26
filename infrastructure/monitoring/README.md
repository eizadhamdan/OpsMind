# Monitoring

* **Phoenix** (`uv run --extra phoenix phoenix serve`, http://localhost:6006): OpenTelemetry traces exported by
  `modules/observability/tracing.py`. OpenInference auto-instrumentation captures google-genai and LangChain/LangGraph
  spans; the gateway adds `llm.model_name` and token counts; every RunStep span carries `opsmind.run_id`.
* **In-app trace explorer** (`/traces/<run>`): RunStep waterfall + ModelCall ledger + judgments + rules + approvals.
* **Gateway usage** (Settings page / `GET /api/models/usage/`): calls, p50/p95 latency, tokens, errors, cache hits,
  would-be cost per model.
