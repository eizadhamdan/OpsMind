#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=config.sh
source "$SCRIPT_DIR/config.sh"
ensure_env
cd "$OPSMIND_ROOT"
uv run python backend/manage.py generate_data --batch batch-001 --incidents 40 --tickets 60
uv run python backend/manage.py fetch_public_docs
uv run python backend/manage.py train_classifiers
printf 'Done. Try: uv run python backend/manage.py investigate --incident INC-1001\n'
