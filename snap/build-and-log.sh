#!/usr/bin/env bash
# Run on the Pi as user pixel (not root). Logs everything for Cursor to read.
set -uo pipefail
ROOT="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
cd "$ROOT"
LOG="$HOME/snapcraft-windows-build.log"

{
  echo "=== CrossForge Windows snap build $(date -Is) ==="
  echo "User: $(whoami)  Arch: $(uname -m)"
  if [[ "$(whoami)" == "root" ]]; then
    echo "ERROR: run as pixel, not root: bash $ROOT/build-and-log.sh"
    exit 1
  fi
  snapcraft --version || true
  echo "--- wipe ALL build trees (app + gnome sdk must stay in sync) ---"
  # Partial wipe leaves gnome/sdk marked "already ran" while prime is empty →
  # missing snap/command-chain/hooks-configure-fonts.
  rm -rf "$ROOT/parts" "$ROOT/stage" "$ROOT/prime" || true
  echo "--- clean ---"
  snapcraft clean || true
  echo "--- pack ---"
  if snapcraft pack --destructive-mode; then
    echo "--- snap files ---"
    find "$ROOT" -maxdepth 1 -name 'crossforge-windows-studio_*.snap' -ls
    ls -t crossforge-windows-studio_*.snap 2>/dev/null | tail -n +2 | while read -r old; do
      echo "Removing old snap: $old"
      rm -f "$old"
    done
    echo "=== SUCCESS $(date -Is) ==="
    exit 0
  else
    echo "=== FAILED $(date -Is) ==="
    latest="$(ls -t "$HOME/.local/state/snapcraft/log"/snapcraft-*.log 2>/dev/null | head -1)"
    if [[ -n "$latest" ]]; then
      echo "--- tail snapcraft log: $latest ---"
      tail -80 "$latest"
    fi
    exit 1
  fi
} 2>&1 | tee "$LOG"
