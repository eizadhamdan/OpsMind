#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=config.sh
source "$SCRIPT_DIR/config.sh"
cd "$OPSMIND_ROOT"
ensure_env

if ! command -v setsid >/dev/null 2>&1; then
  printf 'Missing required command: setsid (install util-linux).\n' >&2
  exit 1
fi

if [[ -n "$QDRANT_BIN" && ( -x "$QDRANT_BIN" || "$(command -v "$QDRANT_BIN" 2>/dev/null || true)" ) ]]; then
  mkdir -p "$QDRANT_DATA_DIR"
  start_process qdrant "$QDRANT_DATA_DIR" "$QDRANT_BIN"
else
  printf 'Qdrant executable not found; set QDRANT_URL= in .env to use embedded mode.\n'
fi

if [[ -n "$MINIO_BIN" && ( -x "$MINIO_BIN" || "$(command -v "$MINIO_BIN" 2>/dev/null || true)" ) ]]; then
  mkdir -p "$MINIO_DATA_DIR"
  minio_root_user="${MINIO_ROOT_USER:-$(read_env_value MINIO_ACCESS_KEY)}"
  minio_root_password="${MINIO_ROOT_PASSWORD:-$(read_env_value MINIO_SECRET_KEY)}"
  MINIO_ROOT_USER="${minio_root_user:-minioadmin}" MINIO_ROOT_PASSWORD="${minio_root_password:-minioadmin}" \
    start_process minio "$OPSMIND_ROOT" "$MINIO_BIN" server "$MINIO_DATA_DIR" --console-address :9001
else
  printf 'MinIO executable not found; set STORAGE_BACKEND=filesystem in .env.\n'
fi

if [[ -n "$NEO4J_BIN" && ( -x "$NEO4J_BIN" || "$(command -v "$NEO4J_BIN" 2>/dev/null || true)" ) ]]; then
  start_process neo4j "$OPSMIND_ROOT" "$NEO4J_BIN" console
else
  printf 'Neo4j executable not found; set NEO4J_ENABLED=false to use PostgreSQL graph tables.\n'
fi

start_process phoenix "$OPSMIND_ROOT" uv run --extra phoenix phoenix serve
sleep 4
start_process backend "$OPSMIND_ROOT" uv run uvicorn opsmind.asgi:application \
  --app-dir backend --host 127.0.0.1 --port 8000

deadline=$((SECONDS + 30))
until (exec 3<>/dev/tcp/127.0.0.1/8000) 2>/dev/null; do
  if ! pid_is_ours "$OPSMIND_PID_DIR/backend.pid"; then
    printf 'Django backend exited during startup. Check %s/backend.log\n' "$OPSMIND_LOG_DIR" >&2
    exit 1
  fi
  if ((SECONDS >= deadline)); then
    printf 'Django backend did not listen on 127.0.0.1:8000 within 30 seconds. Check %s/backend.log\n' "$OPSMIND_LOG_DIR" >&2
    exit 1
  fi
  sleep 0.5
done

if grep -Eq '^[[:space:]]*USE_CELERY[[:space:]]*=[[:space:]]*true([[:space:]]*(#.*)?)?$' .env; then
  start_process worker "$OPSMIND_ROOT/backend" uv run celery -A opsmind worker -l info
  start_process beat "$OPSMIND_ROOT/backend" uv run celery -A opsmind beat -l info
fi
start_process frontend "$OPSMIND_ROOT/frontend" npm run dev

printf 'Open http://localhost:5173 (Phoenix: http://localhost:6006, MinIO console: http://localhost:9001, Neo4j: http://localhost:7474).\n'
printf 'Service logs: %s\nStop all launched services with bash scripts/linux/stop-all.sh\n' "$OPSMIND_LOG_DIR"
