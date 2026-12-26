# Native Windows services (no Docker)

| Service | Get it | Run | Port |
|---|---|---|---|
| PostgreSQL 16 | EDB Windows installer | Windows service (auto) | 5432 |
| Qdrant | GitHub releases → Windows zip (`qdrant.exe`) | `qdrant.exe` (creates `./storage`) | 6333 |
| Neo4j 5 | Neo4j Desktop, or Community Server zip (+ Java 17/21) | Desktop "Start", or `bin\neo4j.bat console` | 7474 / 7687 |
| Memurai (Redis-compatible) | memurai.com Developer edition | Windows service | 6379 |
| MinIO | `minio.exe` from min.io downloads | `minio.exe server C:\tools\minio\data --console-address :9001` | 9000 / 9001 |
| Arize Phoenix | `uv sync --extra phoenix` | `uv run --extra phoenix phoenix serve` | 6006 |

Fallbacks (set in `.env`): `QDRANT_URL=` (empty) → embedded Qdrant at `QDRANT_PATH` (single process only:
also set `USE_CELERY=false`); `NEO4J_ENABLED=false` → PostgreSQL graph tables; `STORAGE_BACKEND=filesystem`;
`USE_CELERY=false` → background threads inside the API process; `PHOENIX_ENABLED=false`.

Neo4j first run: set the password to match `NEO4J_PASSWORD` (Desktop asks on DB creation; server zip:
`bin\neo4j-admin.bat dbms set-initial-password opsmind-neo4j`).
