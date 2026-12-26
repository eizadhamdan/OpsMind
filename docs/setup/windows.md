# Windows setup, step by step

1. Install **uv** (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
   uv installs Python 3.12 automatically if needed.
2. Install **Node.js LTS** and **PostgreSQL 16** (add `C:\Program Files\PostgreSQL\16\bin` to PATH).
3. Optional services (see `infrastructure/windows/README.md`): Qdrant, Neo4j, Memurai, MinIO.
   Edit `scripts/windows/config.ps1` with their paths.
4. `.\scripts\windows\setup.ps1` → creates `.env`, DB, installs deps, migrates, bootstraps.
5. Put your Google AI Studio key in `.env` → `GEMINI_API_KEY=...`.
6. `.\scripts\windows\start-all.ps1` → opens one window per process. Visit http://localhost:5173 (admin / admin).
7. `.\scripts\windows\stop-all.ps1` → stops all processes started by `start-all.ps1` and releases their resources.
8. `.\scripts\windows\seed-demo.ps1` or use the **Data** page to generate the first batch.

Minimal mode (only PostgreSQL + Node): in `.env` set `QDRANT_URL=`, `NEO4J_ENABLED=false`, `STORAGE_BACKEND=filesystem`,
`USE_CELERY=false`, `PHOENIX_ENABLED=false`, then run `start-backend.ps1` and `cd frontend; npm run dev`.

If PowerShell blocks scripts: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
