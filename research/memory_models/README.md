# Memory research track (MeMo-inspired)

`backend/modules/memory/memo/model.py` implements a small **parametric memory**: a learned query adapter `W`
and memory slots `C` trained with softmax cross-entropy on Gemini-generated paraphrased questions. The model's
parameters *are* the memory index (Memory-as-a-Model), complementing vector retrieval.

Train: `uv run python backend/manage.py memory_maintenance train_memo` (or Memory page → Train MeMo model).
Compare: Benchmarks → memory (full history · summary · vector · structured · memo).

Ideas to extend: train on real agent queries logged in `ModelCall`; low-rank adapters instead of a full d×d
`W`; continual learning when memories are superseded; combine memo probabilities with vector scores (hybrid).
