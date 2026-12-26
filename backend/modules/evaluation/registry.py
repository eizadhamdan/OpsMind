from modules.evaluation.suites import agents, infrastructure, judgments, llm, memory, retrieval, security, workflows

SUITES = {
    "retrieval": (retrieval, "Recall@K, nDCG, MRR, latency and indexing cost: BM25 vs dense vs ColBERT vs Gemini-visual vs ColPali vs hybrid; by document complexity"),
    "memory": (memory, "Recall, temporal accuracy, stale memory and conflict resolution across 5 memory strategies incl. MeMo-inspired"),
    "judgments": (judgments, "Accuracy, Brier, ECE, reliability, coverage-vs-error: decision model vs LLM vs open-weight vs classifier"),
    "llm": (llm, "Different Gemini models for planning and reasoning"),
    "agents": (agents, "Task success, tool accuracy and execution trajectory of end-to-end runs"),
    "workflows": (workflows, "Recovery, retries, idempotency and completion (no model calls)"),
    "infrastructure": (infrastructure, "p50/p95 latency, throughput and cost"),
    "security": (security, "Prompt injection, unauthorized tool usage and data isolation"),
}
