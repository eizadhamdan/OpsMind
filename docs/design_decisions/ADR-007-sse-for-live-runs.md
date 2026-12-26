# ADR-007: Server-Sent Events from an append-only RunEvent table
Workers write `RunEvent` rows; an async Django view streams them (cursor = row id). Works across processes without a
message bus, survives reconnects (resume from `after=<id>`), and needs ASGI (uvicorn).
