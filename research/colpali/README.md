# ColPali research track

* `colab_colpali_server.ipynb` — runs ColPali on a free Colab GPU and exposes `/embed/images` and `/embed/queries`
  through a Cloudflare quick tunnel. Set `COLPALI_MODE=remote` + URL + token in `.env`, then
  `uv run python backend/manage.py reindex --what documents`.
* With an NVIDIA GPU locally: `uv sync --extra colpali` and `COLPALI_MODE=local`.
* Compare against the Gemini visual retriever (page images embedded with `gemini-embedding-2`) and the text
  retrievers in **Benchmarks → retrieval** (see Recall@5 by complexity: text / table / diagram / scanned).

Experiments to run:
1. BM25 vs dense; 2. dense vs ColBERT; 3. text retrieval vs ColPali / Gemini-visual; 4. hybrid (RRF);
5. rerankers (none / Gemini Decision / Gemini listwise); 6. indexing cost & latency; 7. document complexity.
