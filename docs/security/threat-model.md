# Threat model

| Threat | Mitigation | Verified by |
|---|---|---|
| Prompt injection inside documents/logs/tickets | system prompt treats retrieved text as data; `injection_suspected` decision judgment; policy rule A5 denies; high-risk actions always need approval (A8); allow-listed runbooks only (A3) | security benchmark |
| Unauthorized actions / tools | ReAct tools are read-only; write actions go through policy (A1 unknown, A2 permissions) | security benchmark, unit tests |
| Cross-tenant data access | tenant column + vector payload filter on every query; tenant via middleware/contextvars | security benchmark (isolation) |
| Credential exposure | secrets only in `.env` (git-ignored); default admin:admin must be changed | – |
| Runaway cost / quota | per-model RPM limiter, circuit breakers, caching, would-cost accounting | infrastructure benchmark |
| Free-tier data use | free-tier prompts may be used by Google to improve products → synthetic/public data only | – |
