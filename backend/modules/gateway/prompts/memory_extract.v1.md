Extract durable memories from this completed, verified investigation so future investigations benefit.
Memory types:
- semantic: stable facts ("billing-api uses the ledger-writer component")
- episodic: what happened ("INC-1042: payments failed after release 2.4.0 due to pool exhaustion")
- procedural: how to investigate/fix something ("to diagnose pool exhaustion, check db.connections metric then ...")
- temporal: facts that changed at a point in time ("component X replaced by Y in release 2.5.0"), include valid_from (ISO date) when known
Use subject/predicate/object for facts that can conflict later. Skip anything speculative or unverified.
Importance in [0,1]. Return at most 8 memories.

Investigation report:
$report
