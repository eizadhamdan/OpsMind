#!/usr/bin/env bash

OPSMIND_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
OPSMIND_STATE_DIR="${OPSMIND_STATE_DIR:-$OPSMIND_ROOT/.opsmind}"
OPSMIND_PID_DIR="$OPSMIND_STATE_DIR/pids"
OPSMIND_LOG_DIR="$OPSMIND_STATE_DIR/logs"

QDRANT_BIN="${QDRANT_BIN:-$(command -v qdrant 2>/dev/null || true)}"
QDRANT_DATA_DIR="${QDRANT_DATA_DIR:-$OPSMIND_ROOT/data/qdrant}"
MINIO_BIN="${MINIO_BIN:-$(command -v minio 2>/dev/null || true)}"
MINIO_DATA_DIR="${MINIO_DATA_DIR:-$OPSMIND_ROOT/data/minio}"
NEO4J_HOME="${NEO4J_HOME:-}"
if [[ -n "$NEO4J_HOME" ]]; then
  NEO4J_BIN="${NEO4J_BIN:-$NEO4J_HOME/bin/neo4j}"
else
  NEO4J_BIN="${NEO4J_BIN:-$(command -v neo4j 2>/dev/null || true)}"
fi

ensure_env() {
  local env_file="$OPSMIND_ROOT/.env"
  if [[ ! -f "$env_file" ]]; then
    cp "$OPSMIND_ROOT/.env.example" "$env_file"
    printf 'Created .env. Add GEMINI_API_KEY before using live model calls.\n'
  fi

  python3 - "$env_file" <<'PY'
import pathlib
import re
import secrets
import sys

path = pathlib.Path(sys.argv[1])
contents = path.read_text()
pattern = re.compile(r"(?m)^[ \t]*DJANGO_SECRET_KEY[ \t]*=[^\r\n]*")
matches = list(pattern.finditer(contents))
needs_secret = not matches or any(
    not (value := match.group().split("=", 1)[1].strip().strip("\"'"))
    or value == "change-me-to-a-long-random-string"
    for match in matches
)
if needs_secret:
    secret = secrets.token_hex(64)
    if matches:
        contents = pattern.sub(f"DJANGO_SECRET_KEY={secret}", contents)
    else:
        if contents and not contents.endswith("\n"):
            contents += "\n"
        contents += f"DJANGO_SECRET_KEY={secret}\n"
    path.write_text(contents)
    print("Generated a random DJANGO_SECRET_KEY in .env.")
PY
}

read_env_value() {
  uv run --quiet python -c 'from dotenv import dotenv_values; import sys; print(dotenv_values(sys.argv[1]).get(sys.argv[2]) or "")' \
    "$OPSMIND_ROOT/.env" "$1"
}

proc_start_ticks() {
  local stat rest
  local -a fields
  [[ -r "/proc/$1/stat" ]] || return 1
  IFS= read -r stat < "/proc/$1/stat" || return 1
  rest="${stat##*) }"
  read -r -a fields <<< "$rest"
  [[ -n "${fields[19]:-}" ]] || return 1
  printf '%s\n' "${fields[19]}"
}

pid_is_ours() {
  local pid_file="$1" pid recorded_ticks current_ticks process_group
  [[ -f "$pid_file" ]] || return 1
  read -r pid recorded_ticks < "$pid_file" || return 1
  [[ "$pid" =~ ^[0-9]+$ && "$pid" -gt 1 && "$recorded_ticks" =~ ^[0-9]+$ ]] || return 1
  current_ticks="$(proc_start_ticks "$pid")" || return 1
  [[ "$current_ticks" == "$recorded_ticks" ]] || return 1
  process_group="$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d '[:space:]')" || return 1
  [[ "$process_group" == "$pid" ]]
}

start_process() {
  local name="$1" working_dir="$2" pid_file logfile pid start_ticks process_group
  shift 2
  pid_file="$OPSMIND_PID_DIR/$name.pid"
  logfile="$OPSMIND_LOG_DIR/$name.log"
  mkdir -p "$OPSMIND_PID_DIR" "$OPSMIND_LOG_DIR"

  if [[ -f "$pid_file" ]]; then
    if pid_is_ours "$pid_file"; then
      printf '%s is already running (PID %s). Stop the stack before starting it again.\n' "$name" "$(head -n 1 "$pid_file")" >&2
      return 1
    fi
    rm -f -- "$pid_file"
  fi

  nohup setsid bash -c 'cd -- "$1"; shift; exec "$@"' opsmind "$working_dir" "$@" \
    >> "$logfile" 2>&1 < /dev/null &
  pid=$!
  sleep 0.3
  if ! kill -0 "$pid" 2>/dev/null; then
    printf 'Could not start %s. See %s\n' "$name" "$logfile" >&2
    tail -n 30 "$logfile" >&2 || true
    return 1
  fi
  process_group="$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d '[:space:]')" || process_group=""
  if [[ "$process_group" != "$pid" ]]; then
    kill -TERM "$pid" 2>/dev/null || true
    printf 'Could not isolate %s in its own process group.\n' "$name" >&2
    return 1
  fi
  start_ticks="$(proc_start_ticks "$pid")" || {
    kill -TERM -- "-$pid" 2>/dev/null || true
    printf 'Could not record the process identity for %s.\n' "$name" >&2
    return 1
  }
  printf '%s %s\n' "$pid" "$start_ticks" > "$pid_file"
  printf 'Started %-8s PID %-7s log: %s\n' "$name" "$pid" "$logfile"
}
