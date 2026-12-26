# ADR-003: All model calls through one gateway, Gemini only (for now)
Every generate/decide/embed call goes through `ModelGateway` → `Provider`. Only `GeminiProvider` (google-genai SDK) and a
`MockProvider` exist; adding a local provider means implementing four methods. Role-based model selection lets the UI
offer dropdowns per role while code stays model-agnostic. Free-tier quotas drive: per-model RPM limiter, caching, fallbacks.
