#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=config.sh
source "$SCRIPT_DIR/config.sh"
cd "$OPSMIND_ROOT"

missing=()
for command_name in uv node npm psql python3 sudo; do
  if ! command -v "$command_name" >/dev/null 2>&1; then
    missing+=("$command_name")
  fi
done
if ((${#missing[@]})); then
  printf 'Missing required commands: %s\nInstall them and run this script again.\n' "${missing[*]}" >&2
  exit 1
fi
if ! command -v setsid >/dev/null 2>&1; then
  printf 'Missing required command: setsid (install util-linux).\n' >&2
  exit 1
fi

ensure_env
printf 'Creating the PostgreSQL role and database (sudo may prompt for your password)...\n'
sudo -u postgres psql -v ON_ERROR_STOP=1 -f "$SCRIPT_DIR/create-database.sql"

printf 'Installing Python dependencies with uv (Python 3.12+)...\n'
uv sync --extra phoenix
printf 'Migrating database and bootstrapping OpsMind...\n'
uv run python backend/manage.py migrate
uv run python backend/manage.py bootstrap

printf 'Installing frontend dependencies...\n'
(
  cd frontend
  npm install
)
printf 'Setup complete. Start everything with bash scripts/linux/start-all.sh\n'
