# Linux setup and scripts

These scripts target Linux distributions with Bash, `setsid` (from util-linux), Python 3.12+, Node.js LTS, PostgreSQL 16, and [uv](https://docs.astral.sh/uv/). The setup script currently assumes PostgreSQL's administrative account is available as the local `postgres` user through `sudo`.

On Debian/Ubuntu, install the system packages and Node.js using your preferred package source, then install `uv` using its [official instructions](https://docs.astral.sh/uv/getting-started/installation/). Start and enable PostgreSQL before setup. Qdrant, Neo4j, and MinIO are optional; Redis is needed when `USE_CELERY=true` (the default). Install these services separately as needed. The optional binaries are detected on `PATH`, or can be specified with `QDRANT_BIN`, `MINIO_BIN`, and `NEO4J_BIN` when running the scripts.

Run all commands from the repository root:

```bash
# Create .env, database, Python/Node dependencies, migrations, and bootstrap data
bash scripts/linux/setup.sh

# Add your Google AI Studio key to .env before live model calls
${EDITOR:-nano} .env

# Start the services (logs are written under .opsmind/logs/)
bash scripts/linux/start-all.sh

# Generate the first demo batch, public sources, and classifier baselines
bash scripts/linux/seed-demo.sh

# Stop only processes launched by start-all.sh
bash scripts/linux/stop-all.sh
```

Open **http://localhost:5173** and log in with **admin / admin**. Change both in `.env` (`OPSMIND_USERNAME`, `OPSMIND_PASSWORD`).

## Optional services and minimal mode

`start-all.sh` starts Qdrant, MinIO, and Neo4j when their executables are available, along with Phoenix, Django, the frontend, and Celery worker/beat when `USE_CELERY=true`. It does not start PostgreSQL or Redis; start those system services separately. MinIO root credentials are read from `MINIO_ACCESS_KEY` and `MINIO_SECRET_KEY` in `.env`.

For minimal mode (PostgreSQL and Node.js only), set the following in `.env`:

```dotenv
QDRANT_URL=
NEO4J_ENABLED=false
STORAGE_BACKEND=filesystem
USE_CELERY=false
PHOENIX_ENABLED=false
```

Then run `bash scripts/linux/start-backend.sh` and, in another terminal, `cd frontend && npm run dev`.

For manual commands or individual services, run `bash scripts/linux/start-backend.sh`, `bash scripts/linux/start-worker.sh`, or the commands in the main [OpsMind README](../../README.md). `start-worker.sh` is intended for use when `USE_CELERY=true`.
