# Judgment research track (Gemini Decision models)

Question: *can specialised decision models improve agent reliability?*

Fair comparison (implemented in `backend/modules/evaluation/suites/judgments.py`):
same input text, same atomic questions, same deterministic train/val/test split (`judgments/datasets.py`),
thresholds tuned on validation only, metrics reported on test.

Approaches: A generative LLM JSON · B Gemini Decision 2/1 · C Gemma (open-weight) self-consistency ·
D TF-IDF + calibrated logistic regression · ensemble (B + A).

Run: `uv run python backend/manage.py run_benchmark --suite judgments --params '{"backends":["decision","llm","classifier"],"limit_test":30}'`
