# Evaluation

* `datasets/retrieval_qrels.jsonl` — appended by every synthetic batch: query → (document title, page, complexity).
  Judgment datasets are derived from labelled incidents/tickets in PostgreSQL (`modules/judgments/datasets.py`).
* `results/` — JSON written by every benchmark run (git-ignored).

Run from the UI (Benchmarks page) or CLI:
```
uv run python backend/manage.py run_benchmark --suite retrieval --params '{"limit": 20}'
```
Suites: retrieval · memory · judgments · llm · agents · workflows · infrastructure · security.
