# Deployment notes (beyond the laptop)

The modular monolith deploys as: 1× ASGI API (uvicorn/gunicorn+uvicorn workers), N× Celery workers (prefork on
Linux), 1× Celery beat, managed PostgreSQL, Qdrant, Neo4j, Redis, S3, and a Phoenix/OTel collector.
Frontend: `npm run build` → static files behind any CDN / reverse proxy that forwards `/api` to the API
(disable proxy buffering for `/api/agents/runs/*/events/` so SSE streams).
Extract an engine into its own service only when its scaling profile differs (e.g. ingestion workers with GPUs).
