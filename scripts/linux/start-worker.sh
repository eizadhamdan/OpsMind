#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=config.sh
source "$SCRIPT_DIR/config.sh"
ensure_env
cd "$OPSMIND_ROOT/backend"
exec uv run celery -A opsmind worker -l info
