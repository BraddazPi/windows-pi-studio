#!/usr/bin/env bash
# Publish DISK Windows zip into Desktop/Disk Installer/Windows/Current
set -euo pipefail
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
PROJECT="${1:-DISK}"
PY="${ROOT}/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  PY="python3"
fi
"$PY" - <<PY
from studio.build_service import run_build_sync
result = run_build_sync("$PROJECT", task="publish", rid="win-x64")
print(result.get("output") or result)
raise SystemExit(0 if result.get("status") == "ok" else 1)
PY
