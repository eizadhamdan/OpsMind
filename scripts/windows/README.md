# Windows setup and scripts

Install [uv](https://docs.astral.sh/uv/), Node.js LTS, and PostgreSQL 16. Add PostgreSQL's `bin` folder to `PATH`. Optional services (Qdrant, Neo4j, Memurai/Redis, and MinIO) are described in [`infrastructure/windows/README.md`](../../infrastructure/windows/README.md). Update the binary paths in `config.ps1` to match your installation.

Run these commands from the repository root in PowerShell:

```powershell
# Create .env, database, Python/Node dependencies, migrations, and bootstrap data
.\scripts\windows\setup.ps1

# Add your Google AI Studio key to .env before live model calls
notepad .env

# Start the services, each in its own PowerShell window
.\scripts\windows\start-all.ps1

# Generate the first demo batch, public sources, and classifier baselines
.\scripts\windows\seed-demo.ps1

# Stop only processes launched by start-all.ps1
.\scripts\windows\stop-all.ps1
```

Open **http://localhost:5173** and log in with **admin / admin**. Change both in `.env` (`OPSMIND_USERNAME`, `OPSMIND_PASSWORD`).

## Optional services and minimal mode

`start-all.ps1` starts Qdrant, MinIO, and Neo4j when their configured executables exist, along with Phoenix, Django, the frontend, and Celery worker/beat when `USE_CELERY=true`. It does not start PostgreSQL or Redis/Memurai; start those separately. For minimal mode (PostgreSQL and Node.js only), set `QDRANT_URL=` (empty), `NEO4J_ENABLED=false`, `STORAGE_BACKEND=filesystem`, `USE_CELERY=false`, and `PHOENIX_ENABLED=false` in `.env`, then run `start-backend.ps1` and `cd frontend; npm run dev`.

For manual commands, run `start-backend.ps1` or `start-worker.ps1`, or use the commands in the main [OpsMind README](../../README.md). `start-worker.ps1` is intended for use when `USE_CELERY=true`.

If PowerShell blocks scripts, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
