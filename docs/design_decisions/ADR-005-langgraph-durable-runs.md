# ADR-005: LangGraph + Postgres checkpointer instead of Temporal (phase 1)
Runs are LangGraph graphs checkpointed in PostgreSQL. Human approval uses `interrupt()`/`Command(resume=...)`; crashed runs
continue from the last checkpoint (`invoke(None)`); actions are idempotent with retries. Temporal can be introduced later
for multi-day workflows without changing node code.
