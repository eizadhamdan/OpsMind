#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=config.sh
source "$SCRIPT_DIR/config.sh"
shopt -s nullglob
pid_files=("$OPSMIND_PID_DIR"/*.pid)
if ((${#pid_files[@]} == 0)); then
  printf 'No OpsMind start-all processes found.\n'
  exit 0
fi

pids=()
failures=()
for pid_file in "${pid_files[@]}"; do
  if pid_is_ours "$pid_file"; then
    read -r pid _ < "$pid_file"
    pids+=("$pid")
    if ! kill -TERM -- "-$pid" 2>/dev/null && kill -0 -- "-$pid" 2>/dev/null; then
      failures+=("Could not send TERM to process group $pid")
    fi
  else
    rm -f -- "$pid_file"
  fi
done

for pid in "${pids[@]}"; do
  for _ in {1..20}; do
    kill -0 -- "-$pid" 2>/dev/null || break
    sleep 0.5
  done
  if kill -0 -- "-$pid" 2>/dev/null; then
    kill -KILL -- "-$pid" 2>/dev/null || failures+=("Could not send KILL to process group $pid")
    sleep 0.2
  fi
  if kill -0 -- "-$pid" 2>/dev/null; then
    failures+=("Process group $pid is still running")
  fi
done

if ((${#failures[@]})); then
  printf '%s\n' "${failures[@]}" >&2
  exit 1
fi
rm -f -- "${pid_files[@]}"
printf 'Stopped all OpsMind start-all processes. Service logs are in %s.\n' "$OPSMIND_LOG_DIR"
