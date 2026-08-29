#!/usr/bin/env bash
# Register (if needed) + upload Windows snap. Run as pixel (not root).
set -uo pipefail
ROOT="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
cd "$ROOT"
LOG="$HOME/snapcraft-windows-upload.log"
NAME="crossforge-windows-studio"
SNAP="$(ls -t ${NAME}_*.snap 2>/dev/null | head -1 || true)"

{
  echo "=== CrossForge Windows snap upload $(date -Is) ==="
  echo "User: $(whoami)  Arch: $(uname -m)"
  if [[ "$(whoami)" == "root" ]]; then
    echo "ERROR: run as pixel, not root: bash $ROOT/upload-and-log.sh"
    exit 1
  fi
  if [[ -z "$SNAP" ]]; then
    echo "ERROR: no ${NAME}_*.snap in $ROOT — build first"
    exit 1
  fi
  echo "Snap: $SNAP ($(du -h "$SNAP" | cut -f1))"
  case "$SNAP" in
    *_1.0.0_*|*_1.0.1_*)
      echo "ERROR: refusing to upload broken $SNAP"
      echo "Build 1.0.3+ first: bash $ROOT/build-and-log.sh"
      exit 1
      ;;
  esac
  # Sanity: launch must use gnome-platform python, not $SNAP/usr/bin/python3
  if unsquashfs -cat "$SNAP" bin/launch 2>/dev/null | grep -q 'SNAP/usr/bin/python3'; then
    echo "ERROR: $SNAP still has broken launch (old python path)"
    echo "Build 1.0.3+ first: bash $ROOT/build-and-log.sh"
    exit 1
  fi
  snapcraft whoami || {
    echo "Not logged in. Run: snapcraft login"
    exit 1
  }
  echo "--- register $NAME (safe if already yours) ---"
  printf 'y\n' | snapcraft register "$NAME" || true
  echo "--- upload --release=stable ---"
  if snapcraft upload "$SNAP" --release=stable; then
    echo "=== SUCCESS $(date -Is) ==="
    exit 0
  else
    echo "=== FAILED $(date -Is) ==="
    exit 1
  fi
} 2>&1 | tee "$LOG"
