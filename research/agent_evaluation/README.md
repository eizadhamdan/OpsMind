# Agent evaluation track

`suites/agents.py` runs end-to-end workflows on incidents with known failure modes and scores task success
(top verified hypothesis names the labelled component / failure mode), tool accuracy, trajectory length,
reflection iterations, verification rate and cost. `suites/llm.py` compares Gemini models for planning and
reasoning in isolation. `suites/workflows.py` tests durability (crash recovery from checkpoints, retries,
idempotency, interrupts) without spending model quota.
