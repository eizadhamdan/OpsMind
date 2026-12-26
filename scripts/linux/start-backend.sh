#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=config.sh
source "$SCRIPT_DIR/config.sh"
cd "$OPSMIND_ROOT"
ensure_env
exec uv run uvicorn opsmind.asgi:application --app-dir backend --host 127.0.0.1 --port 8000 --reload --reload-dir backend
