# Running the benchmarks on the free tier

Free-tier limits are low (check your project's limits in AI Studio). Recommended order:
1. `workflows` (no model calls) and `security` (~8 decision calls).
2. `judgments` with `{"backends":["decision","classifier"],"limit_val":15,"limit_test":15}` then add `"llm"`.
3. `retrieval` with `{"limit":20,"rerankers":["none"]}` (embedding calls are cached across runs), then add `"decision"`.
4. `memory` with `{"limit":6,"train_memo":true}`; set `with_llm_answers` only when you have quota left.
5. `llm` with two models and `limit` 3; `agents` with `limit` 2 (each run is ~15-25 calls).

Every run is saved to `evaluation/results/<suite>_<timestamp>.json` and shown on the Benchmarks page.
